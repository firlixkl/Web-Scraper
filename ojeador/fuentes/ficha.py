"""Visita las fichas que tocan y guarda todos sus datos."""

import logging

from .. import bd, lectura
from ..navegador import SesionCaducada
from ..ritmo import Bloqueado, LimiteAlcanzado

log = logging.getLogger(__name__)


def captar(conn, m, nav) -> dict:
    n = {"fichas": 0, "retirados": 0, "sin_datos": 0}
    for p in bd.fichas_pendientes(conn, m):
        try:
            pagina = nav.ficha(p["url"])
        except (Bloqueado, LimiteAlcanzado, SesionCaducada):
            raise
        except Exception as e:  # un anuncio que falla no detiene a los demás
            log.warning("%s: %s", p["url"], e)
            pagina = {"lineas": [], "selectores": {}}
        if pagina is None:
            bd.observar(conn, m, p["id_externo"], p["url"], "ficha", {"estado": "retirado"})
            n["retirados"] += 1
        elif datos := lectura.ficha(m, pagina):
            bd.observar(conn, m, p["id_externo"], p["url"], "ficha", datos)
            n["fichas"] += 1
        else:
            bd.posponer(conn, m, p["id"])
            n["sin_datos"] += 1
    return n
