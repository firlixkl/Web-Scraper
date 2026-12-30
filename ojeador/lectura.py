"""Convierte el texto visible de una página en datos. Sin navegador ni base de datos."""

import re
import unicodedata
from datetime import datetime, timedelta, timezone

from .config import Mercado

_CORREO = re.compile(r"[\w.+-]+@[\w-]+(?:\.[\w-]+)+")
_TELEFONO = re.compile(r"(?<![\w-])(?:(?:\+|00)34[\s.-]?)?[6789]\d{2}(?:[\s.-]?\d{3}){2}(?![\w-])")
_PRECIO = re.compile(r"(\d{1,3}(?:\.\d{3})+|\d+)(?:,(\d{1,2}))?")
_CON_EURO = re.compile(r"(\d[\d.,]*)\s*€")
_MESES = ("ene", "feb", "mar", "abr", "may", "jun", "jul", "ago", "sep", "oct", "nov", "dic")
_UNIDADES = {"segundo": 1 / 3600, "minuto": 1 / 60, "hora": 1, "dia": 24, "semana": 168,
             "mes": 730, "ano": 8766}


def plano(t: str) -> str:
    """Minúsculas y sin tildes, para comparar."""
    t = unicodedata.normalize("NFKD", t.lower())
    return "".join(c for c in t if not unicodedata.combining(c)).strip()


def quitar_contacto(texto: str) -> str:
    """Tapa correos y teléfonos españoles que el vendedor escriba en el texto."""
    return _TELEFONO.sub("[teléfono]", _CORREO.sub("[correo]", texto))


def precio(texto: str) -> float | None:
    m = _PRECIO.search(texto)
    return float(f"{m[1].replace('.', '')}.{m[2] or 0}") if m else None


def entero(texto: str) -> int | None:
    m = re.search(r"\d+", re.sub(r"(?<=\d)\.(?=\d{3})", "", texto))
    return int(m[0]) if m else None


def fecha(texto: str, ahora: datetime | None = None) -> str | None:
    """Entiende "hace 3 horas", "ayer", "12 dic 2026" y "12/12/2026". Devuelve ISO en UTC."""
    ahora, t = ahora or datetime.now(timezone.utc), plano(texto)
    horas = None
    if m := re.search(r"hace (\d+|una?|unos|unas|mas de una?)?\s*"
                      r"(segundo|minuto|hora|dia|semana|mes|ano)", t):
        horas = (int(m[1]) if m[1] and m[1].isdigit() else 1) * _UNIDADES[m[2]]
    elif re.search(r"\bahora\b|\bhoy\b", t):
        horas = 0
    elif re.search(r"\bayer\b", t):
        horas = 24
    if horas is not None:
        return (ahora - timedelta(hours=horas)).isoformat(timespec="minutes")
    if m := re.search(r"(\d{1,2})[\s/.-]+(?:de )?([a-z]{3,}|\d{1,2})[\s/.-]+(?:de )?(\d{4})", t):
        mes = int(m[2]) if m[2].isdigit() else next(
            (i for i, n in enumerate(_MESES, 1) if m[2].startswith(n)), 0)
        try:
            return datetime(int(m[3]), mes, int(m[1]), tzinfo=timezone.utc).isoformat(timespec="minutes")
        except ValueError:
            return None
    return None


_CONVERTIR = {"texto": quitar_contacto, "entero": entero, "precio": precio, "fecha": fecha}


def campo(definicion: dict, lineas: list[str], por_selector: list[str]):
    """Valor de un campo de la ficha, o None si no aparece."""
    tipo = definicion.get("tipo", "texto")
    if tipo == "imagenes":
        return list(dict.fromkeys(u for u in por_selector if u.startswith("http"))) or None
    if "selector" in definicion:
        candidatos = sorted(por_selector, key=len, reverse=True) \
            if definicion.get("elegir") == "largo" else por_selector
    elif "patron" in definicion:
        candidatos = [m[1] for x in lineas if (m := re.search(definicion["patron"], x, re.I))]
    else:
        candidatos = []
        etiquetas = definicion["etiqueta"]
        for e in map(plano, [etiquetas] if isinstance(etiquetas, str) else etiquetas):
            for i, x in enumerate(lineas):
                if plano(x).rstrip(":") == e:  # la etiqueta en una línea y el valor en la siguiente
                    candidatos += lineas[i + 1:i + 2]
                elif re.match(rf"{re.escape(e)}\s*[:\t]|{re.escape(e)} (?=\d|hace)", plano(x)):
                    candidatos.append(x[len(e):].strip(" :\t"))
    for c in candidatos:
        if c and (valor := _CONVERTIR[tipo](c)) not in (None, ""):
            return valor
    return None


def estado(m: Mercado, lineas: list[str]) -> str | None:
    """None si la página no permite saberlo: mejor un hueco que un dato inventado."""
    vistas = set(map(plano, lineas))
    return next((e for e in ("vendido", "reservado", "activo")
                 if vistas & set(map(plano, m.estados.get(e, [])))), None)


def ficha(m: Mercado, pagina: dict) -> dict | None:
    """Datos de una ficha. None si no se reconoce como la ficha de un anuncio."""
    datos = {n: campo(c, pagina["lineas"], pagina["selectores"].get(n, []))
             for n, c in m.campos.items()}
    datos["estado"] = estado(m, pagina["lineas"])
    if not datos["estado"] or not datos.get("titulo"):
        return None
    if datos["estado"] == "activo" and datos.get("precio") is None:
        return None
    if pagina.get("favorito_mio"):
        datos["favorito_mio"] = 1
    return {k: v for k, v in datos.items() if v is not None}


def tarjeta(m: Mercado, t: dict) -> dict | None:
    """Datos de un anuncio en un listado. None si no parece un anuncio."""
    precios = [precio(x[1]) for l in t["lineas"] for x in _CON_EURO.finditer(l)]
    etiquetas = {plano(x) for e in m.estados.values() for x in e}
    titulo = t["titulo"].strip()
    if corte := m.busqueda.get("titulo_hasta"):
        titulo = re.split(corte, titulo, flags=re.I)[0].strip()
    titulo = titulo or next((x for x in t["lineas"] if "€" not in x and len(x) > 3
                             and plano(x) not in etiquetas), "")
    if not precios or not titulo:
        return None
    datos = {
        "titulo": quitar_contacto(titulo),
        "precio": min(precios) if m.busqueda.get("precio") == "menor" else precios[0],
        "estado": estado(m, t["lineas"]) or "activo",  # si sale en el buscador, está a la venta
        "fotos": [f for f in t["fotos"] if f.startswith("http")][:1],
    }
    return {k: v for k, v in datos.items() if v and (k == "estado" or k in m.campos)}


def aviso(m: Mercado, t: dict, ahora: datetime | None = None) -> dict:
    """Un aviso del panel: de qué tipo es, de qué anuncio y de cuándo."""
    cuando, texto = None, []
    for x in t["lineas"]:
        # "hace 2 h" cambia en cada lectura: es la fecha del aviso, no parte de su texto.
        f = fecha(x, ahora) if len(x) < 30 else None
        if f and not cuando:
            cuando = f
        else:
            texto.append(quitar_contacto(x))
    texto = " ".join(texto)
    tipo = next((n for n, p in m.avisos.get("tipos", {}).items() if re.search(p, plano(texto))), "otro")
    precios = [precio(p[1]) for p in _CON_EURO.finditer(texto)]
    # "de 100 € a 80 €": el nuevo es el menor.
    return {"tipo": tipo, "texto": texto, "fecha": cuando, "precio": min(precios, default=None)}
