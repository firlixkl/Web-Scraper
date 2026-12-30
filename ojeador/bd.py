"""Base de datos SQLite: lo último de cada anuncio, su histórico y sus avisos."""

import json
import sqlite3
from contextlib import contextmanager
from datetime import datetime, timedelta, timezone
from pathlib import Path

from .config import Mercado, ruta_bd

try:
    import fcntl
except ImportError:  # Windows
    fcntl = None
    import msvcrt

ESQUEMA = Path(__file__).with_name("esquema.sql")


def iso(momento: datetime | None = None) -> str:
    return (momento or datetime.now(timezone.utc)).astimezone(timezone.utc).isoformat(
        timespec="milliseconds")


def hace(**k) -> str:
    return iso(datetime.now(timezone.utc) - timedelta(**k))


@contextmanager
def conectar():
    """Abre la base (la crea si no existe) y la cierra al salir."""
    ruta = ruta_bd()
    ruta.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(ruta, timeout=30)
    try:
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA journal_mode=WAL")  # el panel lee mientras se recogen datos
        conn.execute("PRAGMA synchronous=NORMAL")
        conn.execute("PRAGMA foreign_keys=ON")
        conn.executescript(ESQUEMA.read_text(encoding="utf-8"))
        yield conn
        conn.commit()
    finally:
        conn.close()


@contextmanager
def en_exclusiva(plataforma: str):
    """Impide que dos procesos consulten el mismo mercado a la vez."""
    # Al cerrar el archivo, o si el proceso muere, el sistema suelta el bloqueo.
    with open(ruta_bd().with_name(f"{plataforma}.lock"), "a") as f:
        try:
            if fcntl:
                fcntl.flock(f, fcntl.LOCK_EX | fcntl.LOCK_NB)
            else:
                msvcrt.locking(f.fileno(), msvcrt.LK_NBLCK, 1)
        except OSError:
            raise RuntimeError(f"Ya hay otro proceso consultando {plataforma}") from None
        yield


def copia_diaria(conn: sqlite3.Connection, conservar: int = 7) -> Path | None:
    """Una copia por día en datos/copias. Devuelve None si la de hoy ya existe."""
    carpeta = ruta_bd().parent / "copias"
    carpeta.mkdir(exist_ok=True)
    destino = carpeta / f"ojeador-{datetime.now():%Y-%m-%d}.db"
    if destino.exists():
        return None
    provisional = destino.with_suffix(".tmp")
    provisional.unlink(missing_ok=True)
    conn.commit()
    conn.execute("VACUUM INTO ?", (str(provisional),))
    provisional.rename(destino)
    for vieja in sorted(carpeta.glob("ojeador-*.db"))[:-conservar]:
        vieja.unlink()
    return destino


TEXTOS = ("titulo", "descripcion", "fotos")


def _proxima(m: Mercado, primera_vez: str, ahora: datetime) -> str:
    dias = (ahora - datetime.fromisoformat(primera_vez)).total_seconds() / 86400
    tramo = next(t for t in m.cadencia if dias <= t.get("hasta_dias", float("inf")))
    return iso(ahora + timedelta(hours=tramo["cada_horas"]))


def _buscar(conn, m: Mercado, id_externo: str):
    return conn.execute("SELECT * FROM anuncios WHERE plataforma=? AND id_externo=?",
                        (m.nombre, id_externo)).fetchone()


def observar(conn: sqlite3.Connection, m: Mercado, id_externo: str, url: str, fuente: str,
             datos: dict, momento: datetime | None = None, busqueda: str | None = None) -> bool:
    """Añade lo visto al histórico y actualiza la ficha. True si el anuncio es nuevo."""
    ahora = momento or datetime.now(timezone.utc)
    previo = _buscar(conn, m, id_externo)
    antes = json.loads(previo["datos"]) if previo else {}
    es_ficha = fuente == "ficha"
    nuevos = dict(datos)
    if previo and previo["ultima_ficha"] and not es_ficha:
        # El título y la foto de un listado pueden venir recortados: manda la ficha.
        nuevos = {k: v for k, v in nuevos.items() if k not in TEXTOS}
    # Una fecha relativa pierde precisión con el tiempo ("hace 2 meses"): vale la primera.
    actual = {**antes, **nuevos}
    if "fecha_subida" in antes:
        actual["fecha_subida"] = antes["fecha_subida"]
    # En la observación, los textos solo se guardan cuando cambian.
    vistos = {k: v for k, v in nuevos.items() if k not in TEXTOS or antes.get(k) != v}

    primera = previo["primera_vez"] if previo else iso(ahora)
    seguir = actual.get("estado") in (None, "activo", "reservado")
    if not seguir:
        proxima = None
    elif es_ficha:
        proxima = _proxima(m, primera, ahora)
    else:
        # Lo nuevo se visita cuanto antes. Si el listado trae un cambio, también.
        cambio = any(k in antes and antes[k] != datos.get(k, antes[k]) for k in ("precio", "estado"))
        proxima = iso(ahora) if not previo or cambio or not previo["proxima_ficha"] \
            else previo["proxima_ficha"]
    with conn:
        if previo:
            anuncio_id = previo["id"]
            conn.execute(
                """UPDATE anuncios SET url=?, datos=?, ultima_vez=?, proxima_ficha=?,
                       ultima_ficha=CASE WHEN ? THEN ? ELSE ultima_ficha END,
                       urgente=CASE WHEN ? THEN 0 ELSE urgente END,
                       busqueda=COALESCE(busqueda, ?) WHERE id=?""",
                (url, _json(actual), iso(ahora), proxima, es_ficha, iso(ahora), es_ficha,
                 busqueda, anuncio_id))
        else:
            anuncio_id = conn.execute(
                """INSERT INTO anuncios (plataforma, id_externo, url, busqueda, datos, primera_vez,
                       ultima_vez, ultima_ficha, proxima_ficha) VALUES (?,?,?,?,?,?,?,?,?)""",
                (m.nombre, id_externo, url, busqueda, _json(actual), iso(ahora), iso(ahora),
                 iso(ahora) if es_ficha else None, proxima)).lastrowid
        conn.execute("INSERT INTO observaciones (anuncio_id, momento, fuente, datos) VALUES (?,?,?,?)",
                     (anuncio_id, iso(ahora), fuente, _json(vistos)))
    return previo is None


def _json(v) -> str:
    return json.dumps(v, ensure_ascii=False)


def anotar_aviso(conn: sqlite3.Connection, m: Mercado, id_externo: str, url: str,
                 aviso: dict) -> bool:
    """Guarda un aviso y pone su anuncio el primero de la cola. False si ya estaba."""
    ahora = datetime.now(timezone.utc)
    fecha = datetime.fromisoformat(aviso["fecha"]) if aviso["fecha"] else ahora
    # El panel repite los avisos en cada lectura, y "hace 2 días" no da la hora exacta.
    margen = timedelta(hours=36) if aviso["fecha"] else timedelta(days=7)
    previo = _buscar(conn, m, id_externo)
    if previo and conn.execute(
        "SELECT 1 FROM avisos WHERE anuncio_id=? AND texto=? AND fecha BETWEEN ? AND ?",
        (previo["id"], aviso["texto"], iso(fecha - margen), iso(fecha + margen)),
    ).fetchone():
        return False
    with conn:
        # Un favorito marcado a mano puede no haber salido nunca en las búsquedas.
        anuncio_id = previo["id"] if previo else conn.execute(
            """INSERT INTO anuncios (plataforma, id_externo, url, datos, primera_vez, ultima_vez)
               VALUES (?,?,?,'{}',?,?)""",
            (m.nombre, id_externo, url, iso(ahora), iso(ahora))).lastrowid
        conn.execute("""INSERT INTO avisos (anuncio_id, visto, fecha, tipo, texto, precio)
                        VALUES (?,?,?,?,?,?)""",
                     (anuncio_id, iso(ahora), iso(fecha), aviso["tipo"], aviso["texto"],
                      aviso.get("precio")))
        conn.execute("UPDATE anuncios SET urgente=1, proxima_ficha=? WHERE id=?",
                     (iso(ahora), anuncio_id))
    return True


def fichas_pendientes(conn: sqlite3.Connection, m: Mercado) -> list[sqlite3.Row]:
    """Primero lo que tiene un aviso, luego lo nunca visitado y luego lo más atrasado."""
    return conn.execute(
        """SELECT id, id_externo, url FROM anuncios WHERE plataforma=? AND proxima_ficha <= ?
           ORDER BY urgente DESC, ultima_ficha IS NOT NULL, proxima_ficha LIMIT ?""",
        (m.nombre, iso(), m.fichas_por_ronda)).fetchall()


def sin_corazon(conn: sqlite3.Connection, anuncio_id: int) -> bool:
    return not conn.execute("SELECT 1 FROM corazones WHERE anuncio_id=?", (anuncio_id,)).fetchone()


def corazones_sin_confirmar(conn: sqlite3.Connection, m: Mercado) -> int:
    """Los de las últimas 24 horas: señal de que el botón no se reconoce bien."""
    return conn.execute(
        """SELECT count(*) FROM corazones c JOIN anuncios a ON a.id=c.anuncio_id
           WHERE a.plataforma=? AND NOT confirmado AND c.momento > ?""",
        (m.nombre, hace(hours=24))).fetchone()[0]


def anotar_corazon(conn: sqlite3.Connection, anuncio_id: int, confirmado: bool) -> None:
    with conn:
        conn.execute("INSERT INTO corazones (anuncio_id, momento, confirmado) VALUES (?,?,?)",
                     (anuncio_id, iso(), confirmado))


def posponer(conn: sqlite3.Connection, m: Mercado, anuncio_id: int) -> None:
    """La visita no aclaró nada: se reintenta cuando toque, sin tocar el histórico."""
    f = conn.execute("SELECT primera_vez FROM anuncios WHERE id=?", (anuncio_id,)).fetchone()
    with conn:
        conn.execute("UPDATE anuncios SET proxima_ficha=?, urgente=0 WHERE id=?",
                     (_proxima(m, f["primera_vez"], datetime.now(timezone.utc)), anuncio_id))
