"""Descubre anuncios en los listados del mercado."""

import logging
from urllib.parse import quote_plus

from .. import bd, lectura

log = logging.getLogger(__name__)


def captar(conn, m, nav) -> dict:
    n, vistos = {"nuevos": 0, "vistos": 0}, set()
    for b in m.busquedas:
        url = b if b.startswith("http") else m.busqueda["url"].format(texto=quote_plus(b))
        tarjetas = nav.enlaces("busqueda", url)
        leidas = 0
        for t in tarjetas:
            datos = lectura.tarjeta(m, t)
            if datos is None:
                continue
            leidas += 1
            if (id_externo := m.id_de(t["url"])) in vistos:
                continue
            vistos.add(id_externo)
            n["nuevos"] += bd.observar(conn, m, id_externo, t["url"], "busqueda", datos, busqueda=b)
            n["vistos"] += 1
        if not leidas:
            log.warning("%s, '%s': ningún anuncio leído (%d enlaces). ¿Ha cambiado la web?",
                        m.nombre, b, len(tarjetas))
    return n
