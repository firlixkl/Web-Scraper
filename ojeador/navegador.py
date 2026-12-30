"""
Navegador con la sesión de la cuenta. Lee solo lo que se ve en pantalla: ni las API
internas ni los datos ocultos en el código de la página.

Si el mercado rechaza una consulta o muestra un captcha, para: no reintenta, no lo
resuelve ni cambia de identidad.
"""

import os
import shutil
from pathlib import Path
from urllib.parse import urljoin, urlsplit

from .config import Mercado, ruta_bd
from .ritmo import Bloqueado, Freno, LimiteAlcanzado

RECHAZO = (401, 403, 429)

# `caja` sube desde el enlace de un anuncio hasta el recuadro más pequeño que cumple la
# condición, sin llegar a abarcar otro anuncio.
JS_COMUN = """
  const ruta = a => new URL(a.href).pathname;
  const enlaces = [...document.querySelectorAll(`a[href*="${enlace}"]`)].filter(a => a.checkVisibility());
  const caja = (a, vale) => {
    let c = a;
    while (!vale(c.innerText) && c.parentElement && c.parentElement !== document.body) {
      const otros = [...c.parentElement.querySelectorAll(`a[href*="${enlace}"]`)];
      if (otros.some(o => ruta(o) !== ruta(a))) break;
      c = c.parentElement;
    }
    return c;
  };
  const conPrecio = t => t.includes('€');
  const lineas = t => t.split('\\n').map(x => x.trim()).filter(Boolean);
"""

JS_ENLACES = "([enlace, avisos]) => {" + JS_COMUN + """
  return enlaces.map(a => {
    const c = caja(a, avisos ? t => t.trim().length > 15 : conPrecio);
    return {
      href: ruta(a),
      titulo: a.getAttribute('title') || c.querySelector('h1,h2,h3,h4')?.innerText || '',
      lineas: lineas(c.innerText),
      fotos: [...c.querySelectorAll('img')].map(i => i.currentSrc || i.src),
    };
  });
}"""

# Antes de leer se ocultan, solo en nuestra copia de la página, los precios tachados y los
# demás anuncios recomendados, para no mezclar sus datos con los de esta ficha.
JS_FICHA = "([enlace, selectores]) => {" + JS_COMUN + """
  const fuera = enlaces.filter(a => ruta(a) !== location.pathname).map(a => caja(a, conPrecio));
  for (const e of document.querySelectorAll('body *'))
    if (getComputedStyle(e).textDecorationLine.includes('line-through')) fuera.push(e);
  fuera.forEach(e => e.style.setProperty('display', 'none', 'important'));
  const leer = e => e.tagName === 'IMG' ? (e.currentSrc || e.src)
    : (e.innerText?.trim() || e.getAttribute('aria-label') || '');
  return {
    lineas: lineas(document.body.innerText),
    selectores: Object.fromEntries(Object.entries(selectores).map(([n, s]) => [n,
      [...document.querySelectorAll(s)].filter(e => e.checkVisibility()).map(leer).filter(Boolean)])),
  };
}"""

JS_CAPTCHA = """() => /captcha|no eres un robot|eres humano|verificaci[oó]n de seguridad/i
  .test(document.title + ' ' + (document.body?.innerText || '').slice(0, 2000))
  || [...document.querySelectorAll('iframe')].some(f => /captcha/i.test(f.src) && f.checkVisibility())"""


class SesionCaducada(Exception):
    """Hay que volver a iniciar sesión a mano."""


def ruta_sesion(m: Mercado) -> Path:
    return ruta_bd().parent / "sesiones" / f"{m.nombre}.json"


def _guardar_sesion(m: Mercado, contexto) -> None:
    ruta = ruta_sesion(m)
    ruta.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
    provisional = ruta.with_suffix(".tmp")
    provisional.touch(mode=0o600)
    contexto.storage_state(path=provisional)
    provisional.replace(ruta)


def _ruta_chromium(pw) -> str | None:
    """El que se indique; si no, el de Playwright; y si no está, el del sistema (Kali, Debian)."""
    if ruta := os.getenv("CHROMIUM_RUTA"):
        return ruta
    return None if Path(pw.chromium.executable_path).exists() else shutil.which("chromium")


def _lanzar(pw, visible: bool):
    return pw.chromium.launch(headless=not visible, executable_path=_ruta_chromium(pw))


def iniciar_sesion(m: Mercado, esperar=input) -> Path:
    """Abre una ventana para que la persona entre en su cuenta. No se guarda la contraseña."""
    from playwright.sync_api import sync_playwright

    with sync_playwright() as pw:
        navegador = _lanzar(pw, visible=True)
        contexto = navegador.new_context(locale="es-ES")
        contexto.new_page().goto(m.web)
        esperar("Inicia sesión en la ventana y, cuando estés dentro, pulsa Intro aquí. ")
        _guardar_sesion(m, contexto)
        navegador.close()
    return ruta_sesion(m)


class Navegador:
    def __init__(self, m: Mercado, freno: Freno):
        self.m, self.freno = m, freno
        self.espera_ms = int(m.segundos_de_carga * 1000)
        self._pw = self._nav = self._contexto = None
        self._sesion_vista = False

    def __enter__(self):
        return self

    def __exit__(self, *_):
        try:
            if self._sesion_vista:  # los mercados renuevan la sesión con el uso
                _guardar_sesion(self.m, self._contexto)
        finally:
            if self._nav:
                self._nav.close()
            if self._pw:
                self._pw.stop()
            self._pw = self._nav = self._contexto = None

    def _pagina(self):
        if self._contexto is None:
            from playwright.sync_api import sync_playwright

            sesion = ruta_sesion(self.m) if self.m.sesion else None
            if sesion and not sesion.exists():
                raise SesionCaducada(f"{self.m.nombre}: falta iniciar sesión "
                                     f"(python -m ojeador sesion {self.m.nombre})")
            self._pw = sync_playwright().start()
            self._nav = _lanzar(self._pw, visible=False)
            self._contexto = self._nav.new_context(
                locale="es-ES", timezone_id="Europe/Madrid",
                viewport={"width": 1280, "height": 900}, storage_state=sesion)
            self._contexto.route("**/*", self._filtrar)
        return self._contexto.new_page()

    @staticmethod
    def _filtrar(r):
        # Basta la dirección de las fotos: no descargarlas ahorra memoria y tráfico.
        r.abort() if r.request.resource_type in ("image", "media", "font") else r.continue_()

    def _abrir(self, tipo: str, url: str):
        """Devuelve la página cargada, o None si ya no existe."""
        pagina = self._pagina()
        try:
            self.freno.pedir(tipo)
            if self._cargar(pagina, url):
                return pagina
        except BaseException:
            pagina.close()
            raise
        pagina.close()
        return None

    def _cargar(self, pagina, url: str) -> bool:
        codigos, rechazos = [], []
        dominio = ".".join(urlsplit(self.m.web).hostname.split(".")[-2:])

        def vigilar(r):  # solo el código de respuesta, nunca el contenido
            if r.request.is_navigation_request() and r.frame == pagina.main_frame:
                codigos.append(r.status)
            elif (urlsplit(r.url).hostname or "").endswith(dominio) and r.status in (403, 429):
                rechazos.append(r.status)

        pagina.on("response", vigilar)
        try:
            pagina.goto(url, wait_until="domcontentloaded", timeout=60000)
        except Exception:
            # Chromium trata como fallo un 403 o un 404 sin contenido.
            if not codigos or codigos[-1] < 400:
                raise
        codigo = codigos[-1] if codigos else 200
        if codigo in RECHAZO:
            raise Bloqueado(f"{self.m.nombre} respondió {codigo}")
        if codigo >= 500:
            raise RuntimeError(f"{self.m.nombre} respondió {codigo}")
        if codigo in (404, 410):
            return False
        pagina.wait_for_timeout(self.espera_ms)
        if pagina.evaluate(JS_CAPTCHA):
            raise Bloqueado(f"{self.m.nombre} pide un captcha")
        if rechazos and not pagina.locator(f'a[href*="{self.m.enlace}"], h1').count():
            raise Bloqueado(f"{self.m.nombre} respondió {rechazos[0]}")
        if self.m.sesion and self.m.sesion_iniciada and not self._sesion_vista:
            if not pagina.locator(self.m.sesion_iniciada).count():
                raise SesionCaducada(f"{self.m.nombre}: la sesión ha caducado "
                                     f"(python -m ojeador sesion {self.m.nombre})")
            self._sesion_vista = True
        return True

    def enlaces(self, tipo: str, url: str, clic: str = "") -> list[dict]:
        """Bloques visibles que enlazan a un anuncio: tarjetas de un listado o avisos."""
        pagina = self._abrir(tipo, url)
        if pagina is None:
            raise RuntimeError(f"No existe {url}")
        try:
            if clic:
                boton = pagina.locator(clic).first
                if not boton.count():
                    raise RuntimeError(f"{self.m.nombre}: no encuentro el botón de {tipo}")
                antes = {(e["href"], *e["lineas"]) for e in self._leer(pagina, tipo)}
                boton.click()
                pagina.wait_for_timeout(self.espera_ms)
                return [e for e in self._leer(pagina, tipo) if (e["href"], *e["lineas"]) not in antes]
            return self._leer(pagina, tipo)
        finally:
            pagina.close()

    def _leer(self, pagina, tipo: str) -> list[dict]:
        bloques = pagina.evaluate(JS_ENLACES, [self.m.enlace, tipo == "avisos"])
        return [{**b, "url": urljoin(self.m.web, b["href"])} for b in bloques]

    def _se_ve(self, pagina, selector: str) -> bool:
        return pagina.locator(selector).filter(visible=True).count() > 0

    def ficha(self, url: str, marcar=lambda leida: False) -> dict | None:
        """
        Lee una ficha y, si `marcar` lo aprueba al ver lo leído, le da al corazón.
        `corazon` queda en None si no se ha pulsado; si no, dice si se ha confirmado.
        """
        pagina = self._abrir("ficha", url)
        if pagina is None:
            return None
        try:
            selectores = {n: c["selector"] for n, c in self.m.campos.items() if "selector" in c}
            leida = pagina.evaluate(JS_FICHA, [self.m.enlace, selectores])
            f = self.m.favorito
            leida["favorito_mio"] = bool(f) and self._se_ve(pagina, f["marcado"])
            leida["corazon"] = None
            leida["boton_corazon"] = "ya marcado" if leida["favorito_mio"] else (
                "sin marcar" if f and self._se_ve(pagina, f["boton"]) else None)
            # Lo ajeno sigue oculto tras leer, así que el botón visible es el de este anuncio.
            if f and not leida["favorito_mio"] and leida["boton_corazon"] and marcar(leida):
                try:
                    self.freno.pedir("favorito")
                except LimiteAlcanzado:
                    return leida  # la ficha ya está leída: no se pierde
                pagina.locator(f["boton"]).filter(visible=True).first.click(timeout=5000)
                pagina.wait_for_timeout(min(self.espera_ms, 2000))
                leida["corazon"] = self._se_ve(pagina, f["marcado"])
            return leida
        finally:
            pagina.close()
