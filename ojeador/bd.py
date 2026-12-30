"""Base de datos SQLite: ficha de cada anuncio e histórico de capturas."""

import fcntl
import json
import sqlite3
from contextlib import contextmanager
from datetime import datetime, timedelta, timezone
from pathlib import Path

from .config import ConfigMercado, ruta_bd
from .modelo import DESCONOCIDO, RETIRADO, Anuncio, quitar_contacto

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
    with open(ruta_bd().with_name(f"{plataforma}.lock"), "w") as f:
        try:
            fcntl.flock(f, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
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


def _limpiar(a: Anuncio, campos: list[str] | None) -> Anuncio:
    """Quita los campos que la configuración no permite guardar."""
    if campos is not None:
        for campo in ("descripcion", "ciudad", "favoritos", "visitas"):
            if campo not in campos:
                setattr(a, campo, None)
        if "fotos" not in campos:
            a.fotos = []
    a.titulo = quitar_contacto(a.titulo)
    a.descripcion = quitar_contacto(a.descripcion)
    return a


def guardar(
    conn: sqlite3.Connection,
    a: Anuncio,
    origen: str,
    mercado: ConfigMercado | None = None,
    momento: datetime | None = None,
) -> bool:
    """Añade una captura y actualiza la ficha. Devuelve True si el anuncio es nuevo."""
    if a.estado == DESCONOCIDO:
        raise ValueError("Un estado desconocido no se guarda como captura")
    a = _limpiar(a, mercado.campos if mercado else None)
    ahora = iso(momento)
    # Un anuncio nuevo leído en un listado pasa al principio de la cola de revisión.
    revision = "" if a.parcial else ahora
    publicado = iso(a.fecha_publicacion) if a.fecha_publicacion else None

    with conn:
        previo = conn.execute(
            "SELECT * FROM anuncios WHERE plataforma=? AND id_externo=?",
            (a.plataforma, a.id_externo),
        ).fetchone()
        if previo is None:
            anuncio_id = conn.execute(
                """INSERT INTO anuncios (plataforma, id_externo, url, titulo, descripcion, precio,
                       moneda, estado, fotos, ciudad, envio, termino_busqueda, fecha_publicacion,
                       primera_vez, ultima_vez, ultima_revision)
                   VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
                (a.plataforma, a.id_externo, a.url, a.titulo, a.descripcion, a.precio, a.moneda,
                 a.estado, json.dumps(a.fotos), a.ciudad, a.envio, a.termino_busqueda,
                 publicado, ahora, ahora, revision),
            ).lastrowid
        else:
            anuncio_id = previo["id"]
            # Lo que una revisión no trae (None o vacío) no borra lo que ya se sabía.
            # El título de un listado puede venir recortado: manda el de la ficha.
            if a.parcial and previo["ultima_revision"]:
                a.titulo = previo["titulo"]
                a.fotos = []
            conn.execute(
                """UPDATE anuncios SET url=?, titulo=?, descripcion=COALESCE(?, descripcion),
                       precio=COALESCE(?, precio), moneda=?, estado=?, fotos=COALESCE(?, fotos),
                       ciudad=COALESCE(?, ciudad), envio=COALESCE(?, envio),
                       fecha_publicacion=COALESCE(fecha_publicacion, ?), ultima_vez=?,
                       ultima_revision=max(ultima_revision, ?)
                   WHERE id=?""",
                (a.url, a.titulo, a.descripcion, a.precio, a.moneda, a.estado,
                 json.dumps(a.fotos) if a.fotos else None, a.ciudad, a.envio, publicado, ahora,
                 revision, anuncio_id),
            )
        cambia_titulo = previo is None or a.titulo != previo["titulo"]
        cambia_descripcion = previo is None or a.descripcion != previo["descripcion"]
        conn.execute(
            """INSERT INTO capturas (anuncio_id, momento, origen, precio, moneda, estado,
                   favoritos, visitas, titulo, descripcion) VALUES (?,?,?,?,?,?,?,?,?,?)""",
            (anuncio_id, ahora, origen, a.precio, a.moneda, a.estado, a.favoritos, a.visitas,
             a.titulo if cambia_titulo else None, a.descripcion if cambia_descripcion else None),
        )
    return previo is None


def marcar_retirado(conn: sqlite3.Connection, anuncio_id: int) -> None:
    ahora = iso()
    with conn:
        conn.execute("UPDATE anuncios SET estado=?, ultima_vez=?, ultima_revision=? WHERE id=?",
                     (RETIRADO, ahora, ahora, anuncio_id))
        conn.execute(
            """INSERT INTO capturas (anuncio_id, momento, origen, precio, moneda, estado)
               SELECT id, ?, 'seguimiento', precio, moneda, estado FROM anuncios WHERE id=?""",
            (ahora, anuncio_id))


def marcar_revisado(conn: sqlite3.Connection, anuncio_id: int) -> None:
    """Revisión sin conclusión: pasa al final de la cola sin tocar el histórico."""
    with conn:
        conn.execute("UPDATE anuncios SET ultima_revision=? WHERE id=?", (iso(), anuncio_id))


def pendientes_de_revisar(conn: sqlite3.Connection, m: ConfigMercado) -> list[sqlite3.Row]:
    return conn.execute(
        """SELECT id, id_externo, url FROM anuncios
           WHERE plataforma=? AND estado IN ('activo','reservado') AND ultima_revision <= ?
           ORDER BY ultima_revision, id DESC LIMIT ?""",
        (m.nombre, hace(hours=m.horas_entre_revisiones), m.max_revisiones_por_ciclo),
    ).fetchall()
