"""Visita las fichas que tocan, guarda sus datos y, si se quiere, les da al corazón."""

import logging

from .. import bd, lectura
from ..navegador import SesionCaducada
from ..ritmo import Bloqueado, LimiteAlcanzado

log = logging.getLogger(__name__)


def captar(conn, m, nav) -> dict:
    n = {"fichas": 0, "retirados": 0, "sin_datos": 0, "corazones": 0}
    for p in bd.fichas_pendientes(conn, m):
        def marcar(leida) -> bool:
            """Todos los activos, sin elegir: escoger por gusto sesgaría los datos."""
            return (nav.freno.hoy("favorito") < m.favoritos_dia
                    and (lectura.ficha(m, leida) or {}).get("estado") == "activo"
                    and bd.sin_corazon(conn, p["id"])
                    and bd.corazones_sin_confirmar(conn, m) < 3)

        try:
            pagina = nav.ficha(p["url"], marcar)
        except (Bloqueado, LimiteAlcanzado, SesionCaducada):
            raise
        except Exception as e:  # un anuncio que falla no detiene a los demás
            log.warning("%s: %s", p["url"], e)
            bd.posponer(conn, m, p["id"])
            n["sin_datos"] += 1
            continue
        if pagina is None:
            bd.observar(conn, m, p["id_externo"], p["url"], "ficha", {"estado": "retirado"})
            n["retirados"] += 1
        elif datos := lectura.ficha(m, pagina):
            bd.observar(conn, m, p["id_externo"], p["url"], "ficha", datos)
            n["fichas"] += 1
            if pagina["corazon"] is not None:
                bd.anotar_corazon(conn, p["id"], pagina["corazon"])
                n["corazones"] += 1
                if not pagina["corazon"]:
                    log.warning("%s: he pulsado el corazón, pero no lo veo marcado", p["url"])
        else:
            bd.posponer(conn, m, p["id"])
            n["sin_datos"] += 1
    return n
