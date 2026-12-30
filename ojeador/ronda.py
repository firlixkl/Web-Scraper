"""
Una ronda: cada mercado activo pasa por sus fuentes, y después se extraen los datos.

Los mercados van uno detrás de otro, para no tener dos navegadores abiertos a la vez.
"""

import logging
import sqlite3

from . import bd
from .config import Config, Mercado
from .extraccion import extraer_pendientes
from .fuentes import FUENTES
from .navegador import Navegador, SesionCaducada
from .ritmo import Bloqueado, Freno, LimiteAlcanzado

log = logging.getLogger(__name__)


def mercado(conn: sqlite3.Connection, m: Mercado) -> dict:
    """Pasa por las fuentes a las que les toca. Un fallo en una no impide las siguientes."""
    n, freno = {}, Freno(conn, m)
    try:
        with bd.en_exclusiva(m.nombre), Navegador(m, freno) as nav:
            for nombre, captar in FUENTES.items():
                if nombre not in m.fuentes or not freno.toca(nombre):
                    continue
                try:
                    n |= captar(conn, m, nav)
                except (Bloqueado, LimiteAlcanzado, SesionCaducada):
                    raise
                except Exception:
                    log.exception("%s: ha fallado la fuente %s", m.nombre, nombre)
    except LimiteAlcanzado as e:
        log.info("%s", e)
    except SesionCaducada as e:
        log.error("%s", e)
    except Bloqueado as e:
        freno.anotar_bloqueo()
        log.error("%s. Paro %s h sin insistir.", e, m.ritmo.horas_pausa_si_bloqueo)
    return n


def completa(conn: sqlite3.Connection, cfg: Config) -> None:
    for m in cfg.mercados.values():
        if m.activo:
            try:
                log.info("%s: %s", m.nombre, mercado(conn, m))
            except Exception:
                log.exception("%s: la ronda ha fallado", m.nombre)
    try:
        log.info("extracción: %s", extraer_pendientes(conn, cfg.extraccion))
    except Exception:
        log.exception("La extracción ha fallado; lo pendiente se reintenta en la próxima ronda")
    try:
        if copia := bd.copia_diaria(conn):
            log.info("copia de seguridad: %s", copia)
    except Exception:
        log.exception("La copia de seguridad ha fallado")


def probar(conn: sqlite3.Connection, m: Mercado) -> None:
    """Muestra lo que se lee de cada fuente, sin guardar anuncios."""
    from . import lectura

    freno = Freno(conn, m)
    try:
        with bd.en_exclusiva(m.nombre), Navegador(m, freno) as nav:
            if "avisos" in m.fuentes:
                try:
                    avisos = nav.enlaces("avisos", m.avisos["url"], m.avisos.get("clic", ""))
                    print(f"AVISOS: {len(avisos)}")
                    for t in avisos[:5]:
                        a = lectura.aviso(m, t)
                        print(f"  [{a['tipo']}] {a['fecha']} · {a['texto']}")
                except RuntimeError as e:
                    print(f"AVISOS: {e}")
            b = next(iter(m.busquedas), "reloj")
            url = b if b.startswith("http") else m.busqueda["url"].format(texto=b)
            tarjetas = nav.enlaces("busqueda", url)
            leidas = [(t["url"], d) for t in tarjetas if (d := lectura.tarjeta(m, t))]
            print(f"BÚSQUEDA '{b}': {len(leidas)} anuncios de {len(tarjetas)} enlaces")
            for _, d in leidas[:5]:
                print(f"  {d.get('precio')} € · {d['estado']} · {d.get('titulo')}")
            if not leidas:
                return
            url = leidas[0][0]
            pagina = nav.ficha(url) or {"lineas": [], "selectores": {}}
            print(f"FICHA {url}\n  estado: {lectura.estado(m, pagina['lineas']) or 'NO ENCONTRADO'}")
            if m.favorito:
                print(f"  corazón: {pagina.get('boton_corazon') or 'NO ENCONTRADO'} (la prueba no lo pulsa)")
            for nombre, c in m.campos.items():
                v = lectura.campo(c, pagina["lineas"], pagina["selectores"].get(nombre, []))
                print(f"  {nombre}: {'NO ENCONTRADO' if v is None else str(v)[:120]}")
    except Bloqueado:
        freno.anotar_bloqueo()
        raise
