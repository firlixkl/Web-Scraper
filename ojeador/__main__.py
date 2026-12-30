"""Órdenes: python -m ojeador --help"""

import argparse
import json
import logging
import sqlite3
import sys
from datetime import datetime
from zoneinfo import ZoneInfo

from . import bd, ciclo, config
from .bd import hace, iso
from .conectores.web import SITIOS, id_de
from .extraccion import extraer_pendientes
from .modelo import ACTIVO, RESERVADO, Anuncio
from .ritmo import Bloqueado, LimiteAlcanzado

log = logging.getLogger("ojeador")


def importar_sqlite(conn, ruta: str) -> int:
    """Trae los anuncios de la base antigua (relojes.db). Repetirlo no duplica nada."""
    vieja = sqlite3.connect(f"file:{ruta}?mode=ro", uri=True)
    vieja.row_factory = sqlite3.Row
    madrid, n = ZoneInfo("Europe/Madrid"), 0

    def fecha(t, zona=madrid):
        try:
            return datetime.strptime(t, "%Y-%m-%d %H:%M").replace(tzinfo=zona)
        except (TypeError, ValueError):
            return None

    for f in vieja.execute("SELECT * FROM anuncios"):
        # Antes se usaba el id interno del mercado; ahora, el que se ve en la dirección.
        id_externo = (id_de(f["plataforma"], f["url"]) if f["plataforma"] in SITIOS and f["url"]
                      else f["id_externo"])
        ya = conn.execute("SELECT 1 FROM anuncios WHERE plataforma=? AND id_externo=?",
                          (f["plataforma"], id_externo)).fetchone()
        if ya:
            continue
        a = Anuncio(
            plataforma=f["plataforma"], id_externo=id_externo, titulo=f["titulo"] or "",
            url=f["url"] or "", precio=f["precio"], descripcion=f["descripcion"],
            fotos=json.loads(f["fotos"] or "[]"), ciudad=f["ciudad"], envio=bool(f["envio"]),
            # La versión antigua llamaba "vendido" a lo que solo estaba reservado.
            estado=ACTIVO if f["estado"] == "activo" else RESERVADO,
            termino_busqueda=f["termino_busqueda"],
            fecha_publicacion=fecha(f["fecha_publicacion"], ZoneInfo("UTC")),
        )
        bd.guardar(conn, a, "importacion", momento=fecha(f["fecha_scrapeado"]))
        primera, favorito = fecha(f["fecha_primera_vez"]), bool(f["favorito"])
        with conn:
            conn.execute(
                """UPDATE anuncios SET notificado=1, primera_vez=COALESCE(?, primera_vez), favorito=?,
                       favorito_precio_inicial=CASE WHEN ? THEN precio END,
                       favorito_estado_inicial=CASE WHEN ? THEN estado END
                   WHERE plataforma=? AND id_externo=?""",
                (iso(primera) if primera else None, favorito, favorito, favorito,
                 f["plataforma"], id_externo))
        n += 1
    return n


def estado(conn) -> None:
    print("Anuncios:")
    for f in conn.execute("SELECT plataforma, estado, count(*) n FROM anuncios GROUP BY 1,2 ORDER BY 1,2"):
        print(f"  {f['plataforma']:<10} {f['estado']:<10} {f['n']}")
    f = conn.execute("SELECT count(*) n FROM capturas").fetchone()
    e = conn.execute("SELECT count(*) n, count(*) FILTER (WHERE dudoso) d FROM extracciones").fetchone()
    print(f"Capturas: {f['n']}\nExtracciones: {e['n']} ({e['d']} dudosas)\nConsultas en 24 h:")
    for f in conn.execute("""SELECT plataforma, count(*) n, max(bloqueada) b FROM consultas
                             WHERE momento > ? GROUP BY 1""", (hace(hours=24),)):
        print(f"  {f['plataforma']:<10} {f['n']}{'  (bloqueado)' if f['b'] else ''}")


def main() -> int:
    p = argparse.ArgumentParser(prog="ojeador")
    p.add_argument("--config", help="ruta de config.yaml")
    s = p.add_subparsers(dest="orden", required=True)
    s.add_parser("ciclo", help="un ciclo completo y termina")
    for orden, ayuda in (("buscar", "solo buscar anuncios"), ("seguir", "solo revisar los conocidos"),
                         ("probar", "una consulta de muestra, sin guardar anuncios")):
        s.add_parser(orden, help=ayuda).add_argument("mercado")
    s.add_parser("extraer", help="solo extraer datos de los textos")
    s.add_parser("estado", help="resumen de lo guardado")
    s.add_parser("importar", help="traer la base antigua").add_argument("archivo")
    args = p.parse_args()
    logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s")
    logging.getLogger("httpx").setLevel(logging.WARNING)

    try:
        with bd.conectar() as conn:
            if args.orden == "estado":
                estado(conn)
                return 0
            if args.orden == "importar":
                print(f"{importar_sqlite(conn, args.archivo)} anuncios importados")
                return 0
            cfg = config.leer(args.config)
            if args.orden in ("buscar", "seguir", "probar"):
                m = cfg.mercados.get(args.mercado)
                if m is None or not (m.activo or args.orden == "probar"):
                    raise config.ErrorConfig(f"{args.mercado} no está activo en config.yaml")
                if args.orden == "probar":
                    ciclo.probar(conn, m)
                    return 0
                buscar = args.orden == "buscar"
                print(ciclo.mercado(conn, m, buscar=buscar, seguir=not buscar))
            elif args.orden == "extraer":
                print(extraer_pendientes(conn, cfg.extraccion))
            elif args.orden == "ciclo":
                ciclo.completo(conn, cfg)
    except (config.ErrorConfig, LimiteAlcanzado, Bloqueado) as e:
        print(f"Error: {e}", file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())
