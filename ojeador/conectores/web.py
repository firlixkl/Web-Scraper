"""
Conector de Wallapop y Vinted: lee las páginas públicas como cualquier usuario.

El permiso de ambos cubre lo visible en la web, para uso privado y de estudio y a ritmo
moderado. Por eso se abre la página en un navegador, sin iniciar sesión, y se lee solo el
texto visible: ni la API interna ni los datos ocultos en el código de la página.

Si el mercado rechaza una consulta o muestra un captcha, para: no reintenta, no lo
resuelve ni cambia de identidad.
"""

import logging
import os
import re
from dataclasses import dataclass
from urllib.parse import urlencode, urljoin, urlsplit

from ..config import ConfigMercado
from ..modelo import ACTIVO, DESCONOCIDO, RESERVADO, VENDIDO, Anuncio
from ..ritmo import Bloqueado, Ritmo

log = logging.getLogger(__name__)

RECHAZO = (401, 403, 429)
_PRECIO = re.compile(r"(\d{1,3}(?:\.\d{3})+|\d+)(?:,(\d{1,2}))?\s*€")
_ETIQUETAS = {"vendido": VENDIDO, "reservado": RESERVADO}
_COMPRA = re.compile(r"comprar|chat|hacer (una )?oferta")


@dataclass(frozen=True)
class Sitio:
    web: str
    busqueda: str  # dirección del buscador
    parametros: dict  # nombre de cada filtro en la dirección
    fijos: dict
    enlace: str  # cómo empieza la dirección de un anuncio
    id: str  # dónde está su número


SITIOS = {
    "wallapop": Sitio(
        "https://es.wallapop.com", "/app/search",
        {"termino": "keywords", "precio_min": "min_sale_price", "precio_max": "max_sale_price"},
        {"order_by": "newest"}, "/item/", r"-(\d{6,})$"),
    "vinted": Sitio(
        "https://www.vinted.es", "/catalog",
        {"termino": "search_text", "precio_min": "price_from", "precio_max": "price_to"},
        {"order": "newest_first"}, "/items/", r"^(\d{6,})"),
}

# Funciones comunes a los dos guiones. `tarjeta` sube desde un enlace hasta el recuadro
# más pequeño que muestra su precio, sin llegar a abarcar otro anuncio.
JS_COMUN = """
  const visible = e => e.checkVisibility();
  const ruta = a => new URL(a.href).pathname;
  const enlaces = [...document.querySelectorAll(`a[href*="${enlace}"]`)].filter(visible);
  const tarjeta = a => {
    let caja = a;
    while (!caja.innerText.includes('€') && caja.parentElement !== document.body) {
      const otros = [...caja.parentElement.querySelectorAll(`a[href*="${enlace}"]`)];
      if (otros.some(o => ruta(o) !== ruta(a))) break;
      caja = caja.parentElement;
    }
    return caja;
  };
"""

JS_TARJETAS = "(enlace) => {" + JS_COMUN + """
  return enlaces.map(a => {
    const caja = tarjeta(a);
    return {
      href: ruta(a),
      titulo: a.getAttribute('title') || caja.querySelector('h1,h2,h3,h4')?.innerText || '',
      lineas: caja.innerText.split('\\n').map(t => t.trim()).filter(Boolean),
      fotos: [...caja.querySelectorAll('img')].map(i => i.currentSrc || i.src),
    };
  });
}"""

# Se ignoran las tarjetas de otros anuncios recomendados en la misma página.
JS_FICHA = "([enlace, selectores]) => {" + JS_COMUN + """
  const ajenas = enlaces.filter(a => ruta(a) !== location.pathname).map(tarjeta);
  const propio = e => visible(e) && !ajenas.some(t => t.contains(e));
  const todos = s => [...document.querySelectorAll(s)].filter(propio);
  const textos = s => s ? todos(s).map(e => e.innerText.trim()).filter(Boolean) : [];
  const cortos = todos('body *').filter(e => e.innerText && e.innerText.length < 40);
  const tachado = e => getComputedStyle(e).textDecorationLine.includes('line-through')
                       || e.closest('s,del');
  return {
    titulo: textos('h1')[0] || '',
    precios: cortos.filter(e => !tachado(e)).map(e => e.innerText.trim()),
    etiquetas: cortos.map(e => e.innerText.trim().toLowerCase()),
    botones: textos('button, a, [role=button]').map(t => t.toLowerCase()),
    fotos: todos('img').map(i => i.currentSrc || i.src),
    campos: Object.fromEntries(Object.entries(selectores).map(([k, s]) => [k, textos(s)])),
  };
}"""

JS_CAPTCHA = """() => /captcha|no eres un robot|eres humano|verificaci[oó]n de seguridad/i
  .test(document.title + ' ' + (document.body?.innerText || '').slice(0, 2000))
  || [...document.querySelectorAll('iframe')].some(f => /captcha/i.test(f.src) && f.checkVisibility())"""

SELECTORES = {"precio": "", "descripcion": '[class*="description" i], [itemprop=description]',
              "ciudad": "", "favoritos": "", "visitas": ""}


def precio(texto: str) -> float | None:
    m = _PRECIO.search(texto)
    return float(f"{m[1].replace('.', '')}.{m[2] or 0}") if m else None


def id_de(plataforma: str, url: str) -> str:
    """El número de la dirección, que no cambia aunque cambie el título."""
    slug = urlsplit(url).path.rstrip("/").rsplit("/", 1)[-1]
    m = re.search(SITIOS[plataforma].id, slug)
    return m[1] if m else slug


def _fotos(urls) -> list[str]:
    return list(dict.fromkeys(u for u in urls if u.startswith("http")))


def _entero(textos: list[str]) -> int | None:
    m = re.search(r"\d+", textos[0].replace(".", "")) if textos else None
    return int(m[0]) if m else None


def _titulo(texto: str) -> str:
    # Vinted añade marca, estado y precios: "Seiko 5, marca: Seiko, estado: Bueno, 85,00 €".
    return re.split(r",\s*(?:marca|estado|talla)\s*:", texto, flags=re.I)[0].strip()


def de_tarjeta(plataforma: str, t: dict, termino: str | None = None) -> Anuncio | None:
    lineas = t["lineas"]
    # Vinted enseña dos precios, sin y con su comisión: el del vendedor es el menor.
    precios = [p for p in map(precio, lineas) if p is not None]
    estado = next((_ETIQUETAS[x.lower()] for x in lineas if x.lower() in _ETIQUETAS), ACTIVO)
    titulo = _titulo(t["titulo"]) or next(
        (x for x in lineas if precio(x) is None and x.lower() not in _ETIQUETAS and len(x) > 3), "")
    if not precios or not titulo:
        return None
    url = urljoin(SITIOS[plataforma].web, t["href"])
    valor = min(precios) if plataforma == "vinted" else precios[0]
    return Anuncio(plataforma, id_de(plataforma, url), titulo, url, valor, estado=estado,
                   fotos=_fotos(t["fotos"]), termino_busqueda=termino, parcial=True)


def de_ficha(plataforma: str, f: dict, id_externo: str, url: str) -> Anuncio:
    c = f["campos"]
    candidatos = c.get("precio") or [x for x in f["precios"] if _PRECIO.fullmatch(x)]
    valor = next((p for p in map(precio, candidatos) if p is not None), None)
    estado = next((_ETIQUETAS[x] for x in f["etiquetas"] if x in _ETIQUETAS), None)
    if estado is None and any(_COMPRA.match(b) for b in f["botones"]):
        estado = ACTIVO
    # Sin etiqueta ni botón de compra no se puede afirmar que siga a la venta.
    if estado is None or not f["titulo"] or (valor is None and estado == ACTIVO):
        return Anuncio(plataforma, id_externo, "", url, None, estado=DESCONOCIDO)
    return Anuncio(
        plataforma, id_externo, f["titulo"], url, valor, estado=estado,
        descripcion=max(c.get("descripcion") or [None], key=lambda t: len(t or "")),
        fotos=_fotos(f["fotos"]),
        ciudad=next(iter(c.get("ciudad") or []), None),
        favoritos=_entero(c.get("favoritos") or []),
        visitas=_entero(c.get("visitas") or []),
    )


class ConectorWeb:
    def __init__(self, m: ConfigMercado, ritmo: Ritmo):
        self.m, self.ritmo, self.op = m, ritmo, m.opciones
        self.sitio = SITIOS[m.nombre]
        self.espera_ms = int(self.op.get("segundos_de_carga", 6) * 1000)
        self._pw = self._navegador = self._contexto = None

    def _pagina(self):
        if self._contexto is None:
            from playwright.sync_api import sync_playwright

            self._pw = sync_playwright().start()
            self._navegador = self._pw.chromium.launch(
                headless=True, executable_path=os.getenv("CHROMIUM_RUTA") or None)
            self._contexto = self._navegador.new_context(
                locale="es-ES", timezone_id="Europe/Madrid", viewport={"width": 1280, "height": 900})
            self._contexto.route("**/*", self._filtrar)
        return self._contexto.new_page()

    @staticmethod
    def _filtrar(r):
        # Basta la dirección de las fotos: no descargarlas ahorra memoria y tráfico.
        r.abort() if r.request.resource_type in ("image", "media", "font") else r.continue_()

    def _abrir(self, pagina, url: str) -> int | None:
        """Carga la página y devuelve su código de respuesta."""
        codigos = []
        pagina.on("response", lambda r: codigos.append(r.status)
                  if r.request.is_navigation_request() and r.frame == pagina.main_frame else None)
        try:
            pagina.goto(url, wait_until="domcontentloaded", timeout=60000)
        except Exception:
            # Chromium trata como fallo un 403 o un 404 sin contenido.
            if not codigos or codigos[-1] < 400:
                raise
        codigo = codigos[-1] if codigos else None
        if codigo in RECHAZO:
            raise Bloqueado(f"{self.m.nombre} respondió {codigo}")
        if codigo is not None and codigo >= 500:
            raise RuntimeError(f"{self.m.nombre} respondió {codigo}")
        pagina.wait_for_timeout(self.espera_ms)
        if codigo not in (404, 410) and pagina.evaluate(JS_CAPTCHA):
            raise Bloqueado(f"{self.m.nombre} pide un captcha")
        return codigo

    def url_busqueda(self, termino: str) -> str:
        valores = {"termino": termino, **self.op}
        q = {p: valores[c] for c, p in self.sitio.parametros.items() if valores.get(c) is not None}
        return f"{self.sitio.web}{self.sitio.busqueda}?{urlencode(q | self.sitio.fijos)}"

    def buscar(self):
        for termino in self.m.terminos:
            yield from self._buscar_termino(termino)

    def _buscar_termino(self, termino: str):
        rechazos = []
        dominio = urlsplit(self.sitio.web).hostname.split(".", 1)[-1]

        def vigilar(r):  # solo el código de respuesta, nunca el contenido
            if (urlsplit(r.url).hostname or "").endswith(dominio) and r.status in RECHAZO:
                rechazos.append(r.status)

        self.ritmo.pedir("busqueda")
        pagina = self._pagina()
        try:
            pagina.on("response", vigilar)
            self._abrir(pagina, self.url_busqueda(termino))
            tarjetas = pagina.evaluate(JS_TARJETAS, self.sitio.enlace)
            if rechazos and not tarjetas:
                raise Bloqueado(f"{self.m.nombre} respondió {rechazos[0]}")
        finally:
            pagina.close()

        anuncios = [a for t in tarjetas if (a := de_tarjeta(self.m.nombre, t, termino))]
        if not anuncios:
            log.warning("%s, '%s': no se ha leído ningún anuncio (%d tarjetas). ¿Ha cambiado la web?",
                        self.m.nombre, termino, len(tarjetas))
        yield from anuncios

    def revisar(self, id_externo, url):
        self.ritmo.pedir("seguimiento")
        pagina = self._pagina()
        try:
            if self._abrir(pagina, url) in (404, 410):
                return None
            selectores = {**SELECTORES, **(self.op.get("selectores") or {})}
            f = pagina.evaluate(JS_FICHA, [self.sitio.enlace, selectores])
            return de_ficha(self.m.nombre, f, id_externo, url)
        finally:
            pagina.close()

    def cerrar(self):
        if self._navegador:
            self._navegador.close()
        if self._pw:
            self._pw.stop()
        self._pw = self._navegador = self._contexto = None
