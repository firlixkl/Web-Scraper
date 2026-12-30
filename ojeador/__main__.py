"""Órdenes: python -m ojeador --help"""

import argparse
import json
import logging
import random
import sqlite3
import sys
import time
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

from . import bd, config, navegador, ronda
from .extraccion import extraer_pendientes
from .lectura import quitar_contacto
from .ritmo import Bloqueado, LimiteAlcanzado

log = logging.getLogger("ojeador")


def importar(conn, ruta: str) -> int:
    """Trae los anuncios de la base antigua (relojes.db). Repetirlo no duplica nada."""
    vieja = sqlite3.connect(f"file:{ruta}?mode=ro", uri=True)
    vieja.row_factory = sqlite3.Row
    n = 0

    def fecha(t, zona="Europe/Madrid"):
        try:
            return datetime.strptime(t, "%Y-%m-%d %H:%M").replace(tzinfo=ZoneInfo(zona))
        except (TypeError, ValueError):
            return None

    for f in vieja.execute("SELECT * FROM anuncios WHERE url IS NOT NULL"):
        m = config.mercado(f["plataforma"])
        id_externo = m.id_de(f["url"])
        if conn.execute("SELECT 1 FROM anuncios WHERE plataforma=? AND id_externo=?",
                        (m.nombre, id_externo)).fetchone():
            continue
        subida = fecha(f["fecha_publicacion"], "UTC")
        datos = {
            "titulo": quitar_contacto(f["titulo"] or ""),
            "descripcion": quitar_contacto(f["descripcion"] or ""), "precio": f["precio"],
            # La versión antigua llamaba "vendido" a lo que solo estaba reservado.
            "estado": "activo" if f["estado"] == "activo" else "reservado",
            "ciudad": f["ciudad"], "fotos": json.loads(f["fotos"] or "[]"),
            "fecha_subida": bd.iso(subida) if subida else None,
        }
        bd.observar(conn, m, id_externo, f["url"], "importacion",
                    {k: v for k, v in datos.items() if v not in (None, "", [])},
                    momento=fecha(f["fecha_scrapeado"]), busqueda=f["termino_busqueda"])
        primera, favorito = fecha(f["fecha_primera_vez"]), bool(f["favorito"])
        with conn:
            conn.execute(
                """UPDATE anuncios SET notificado=1, primera_vez=COALESCE(?, primera_vez), favorito=?,
                       favorito_precio_inicial=CASE WHEN ? THEN precio END,
                       favorito_estado_inicial=CASE WHEN ? THEN estado END
                   WHERE plataforma=? AND id_externo=?""",
                (bd.iso(primera) if primera else None, favorito, favorito, favorito,
                 m.nombre, id_externo))
        n += 1
    return n


def estado(conn, cfg: config.Config) -> None:
    for m in cfg.mercados.values():
        p = (m.nombre,)
        por_estado = conn.execute("""SELECT COALESCE(estado, 'sin visitar') e, count(*) n FROM anuncios
                                     WHERE plataforma=? GROUP BY 1 ORDER BY 2 DESC""", p).fetchall()
        c = conn.execute("""SELECT count(*) n, max(bloqueada) b FROM consultas
                            WHERE plataforma=? AND momento > ?""", (*p, bd.hace(hours=24))).fetchone()
        print(f"{m.nombre}: {', '.join(f'{f[1]} {f[0]}' for f in por_estado) or 'sin anuncios'}")
        print(f"  consultas en 24 h: {c['n']} de {m.ritmo.max_dia}{' · BLOQUEADO' if c['b'] else ''}")
        for f in conn.execute("""SELECT v.tipo, count(*) n FROM avisos v JOIN anuncios a
                                 ON a.id=v.anuncio_id WHERE a.plataforma=? GROUP BY 1""", p):
            print(f"  avisos de {f['tipo']}: {f['n']}")
        # Si un campo cae a 0 %, lo normal es que la web haya cambiado.
        fichas = [json.loads(f["datos"]) for f in conn.execute(
            "SELECT datos FROM anuncios WHERE plataforma=? AND ultima_ficha > ?",
            (*p, bd.hace(days=7)))]
        if fichas:
            print("  datos en las fichas de 7 días: " + ", ".join(
                f"{c} {100 * sum(c in d for d in fichas) // len(fichas)} %" for c in m.campos))
    e = conn.execute("SELECT count(*) n, COALESCE(sum(dudoso), 0) d FROM extracciones").fetchone()
    print(f"extracciones: {e['n']} ({e['d']} dudosas)")


def servicio(ruta_config) -> None:
    """Rondas sin parar. Sirve igual en un servidor, un ordenador o un móvil."""
    while True:
        cfg = config.leer(ruta_config)  # los cambios en config.yaml valen desde la ronda siguiente
        try:
            with bd.conectar() as conn:
                ronda.completa(conn, cfg)
        except Exception:
            log.exception("Ronda fallida; se reintenta en la siguiente")
        espera = random.uniform(*cfg.minutos_entre_rondas)  # desde que acaba la ronda
        log.info("Próxima ronda a las %s", f"{datetime.now() + timedelta(minutes=espera):%H:%M}")
        time.sleep(espera * 60)


def main() -> int:
    p = argparse.ArgumentParser(prog="ojeador")
    p.add_argument("--config", help="ruta de config.yaml")
    s = p.add_subparsers(dest="orden", required=True)
    s.add_parser("servicio", help="rondas sin parar")
    s.add_parser("ronda", help="una ronda y termina")
    s.add_parser("sesion", help="entrar en tu cuenta (abre una ventana)").add_argument("mercado")
    s.add_parser("probar", help="ver qué se lee, sin guardar anuncios").add_argument("mercado")
    s.add_parser("extraer", help="solo extraer datos de los textos")
    s.add_parser("estado", help="resumen de lo guardado")
    s.add_parser("importar", help="traer la base antigua").add_argument("archivo")
    args = p.parse_args()
    logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s")

    try:
        cfg = config.leer(args.config)
        if args.orden in ("sesion", "probar") and args.mercado not in cfg.mercados:
            raise config.ErrorConfig(f"{args.mercado} no está en config.yaml")
        if args.orden == "sesion":
            print("Sesión guardada en", navegador.iniciar_sesion(cfg.mercados[args.mercado]))
        elif args.orden == "servicio":
            servicio(args.config)
        else:
            with bd.conectar() as conn:
                if args.orden == "ronda":
                    ronda.completa(conn, cfg)
                elif args.orden == "probar":
                    ronda.probar(conn, cfg.mercados[args.mercado])
                elif args.orden == "extraer":
                    print(extraer_pendientes(conn, cfg.extraccion))
                elif args.orden == "estado":
                    estado(conn, cfg)
                elif args.orden == "importar":
                    print(f"{importar(conn, args.archivo)} anuncios importados")
    except (config.ErrorConfig, LimiteAlcanzado, Bloqueado, navegador.SesionCaducada) as e:
        print(f"Error: {e}", file=sys.stderr)
        return 2
    except KeyboardInterrupt:
        return 130
    return 0


if __name__ == "__main__":
    sys.exit(main())
