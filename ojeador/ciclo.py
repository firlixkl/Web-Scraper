"""
Un ciclo: buscar anuncios, revisar los conocidos y extraer sus datos.

Los mercados van uno detrás de otro, para no tener dos navegadores abiertos a la vez.
"""

import logging
import sqlite3
from dataclasses import replace

from . import bd, conectores
from .config import Config, ConfigMercado
from .extraccion import extraer_pendientes
from .modelo import DESCONOCIDO
from .ritmo import Bloqueado, LimiteAlcanzado, Ritmo

log = logging.getLogger(__name__)


def mercado(conn: sqlite3.Connection, m: ConfigMercado, buscar=True, seguir=True) -> dict:
    n = {"nuevos": 0, "vistos": 0, "revisados": 0, "retirados": 0, "sin_datos": 0}
    ritmo = Ritmo(conn, m)
    conector = conectores.crear(m, ritmo)
    try:
        with bd.en_exclusiva(m.nombre):
            if buscar:
                vistos = set()
                for a in conector.buscar():
                    if a.id_externo in vistos:
                        continue
                    vistos.add(a.id_externo)
                    n["nuevos"] += bd.guardar(conn, a, "busqueda", m)
                    n["vistos"] += 1
            for p in bd.pendientes_de_revisar(conn, m) if seguir else []:
                try:
                    a = conector.revisar(p["id_externo"], p["url"])
                except (LimiteAlcanzado, Bloqueado):
                    raise
                except Exception as e:  # un anuncio que falla no detiene a los demás
                    log.warning("%s: no se pudo revisar: %s", p["url"], e)
                    bd.marcar_revisado(conn, p["id"])
                    n["sin_datos"] += 1
                    continue
                if a is None:
                    bd.marcar_retirado(conn, p["id"])
                    n["retirados"] += 1
                elif a.estado == DESCONOCIDO:
                    bd.marcar_revisado(conn, p["id"])
                    n["sin_datos"] += 1
                else:
                    bd.guardar(conn, a, "seguimiento", m)
                    n["revisados"] += 1
    except LimiteAlcanzado as e:
        log.info("%s", e)
    except Bloqueado as e:
        ritmo.anotar_bloqueo()
        log.error("%s. Paro %s h sin insistir.", e, m.horas_pausa_si_bloqueo)
    finally:
        conector.cerrar()
    return n


def probar(conn: sqlite3.Connection, m: ConfigMercado) -> None:
    """Una búsqueda y una ficha, mostradas en pantalla. No guarda anuncios."""
    ritmo = Ritmo(conn, m)
    conector = conectores.crear(replace(m, terminos=m.terminos[:1]), ritmo)
    try:
        with bd.en_exclusiva(m.nombre):
            anuncios = list(conector.buscar())
            print(f"{len(anuncios)} anuncios en la búsqueda")
            for a in anuncios[:5]:
                print(f"  {a.precio} € · {a.estado} · {a.titulo} · {a.url}")
            if anuncios:
                print("Ficha del primero:", conector.revisar(anuncios[0].id_externo, anuncios[0].url))
    except Bloqueado:
        ritmo.anotar_bloqueo()
        raise
    finally:
        conector.cerrar()


def completo(conn: sqlite3.Connection, cfg: Config) -> None:
    for m in cfg.mercados.values():
        if not m.activo:
            continue
        try:
            log.info("%s: %s", m.nombre, mercado(conn, m))
        except Exception:
            log.exception("%s: el ciclo ha fallado", m.nombre)
    try:
        log.info("extracción: %s", extraer_pendientes(conn, cfg.extraccion))
    except Exception:
        log.exception("La extracción ha fallado; lo pendiente se reintenta en el próximo ciclo")
    try:
        if copia := bd.copia_diaria(conn):
            log.info("copia de seguridad: %s", copia)
    except Exception:
        log.exception("La copia de seguridad ha fallado")
