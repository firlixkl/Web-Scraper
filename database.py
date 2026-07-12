"""
Módulo 2 — Base de datos SQLite.
Guarda todos los anuncios encontrados por el scraper.
Evita duplicados: si un anuncio ya existe, actualiza su precio y estado.
"""

import sqlite3
import logging
from datetime import datetime
from pathlib import Path

log = logging.getLogger(__name__)

DB_PATH = Path(__file__).parent / "relojes.db"


def conectar() -> sqlite3.Connection:
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row  # permite acceder por nombre de columna
   
    return conn


def inicializar():
    """Crea la tabla si no existe. Seguro llamarlo siempre al arrancar."""
    with conectar() as conn:
        conn.execute("""
            CREATE TABLE IF NOT EXISTS anuncios (
                id                INTEGER PRIMARY KEY AUTOINCREMENT,
                id_externo        TEXT NOT NULL,
                plataforma        TEXT NOT NULL,
                titulo            TEXT,
                descripcion       TEXT,
                precio            REAL,
                fotos             TEXT,      -- JSON string con lista de URLs
                url               TEXT,
                favorito          INTEGER NOT NULL DEFAULT 0 CHECK (favorito IN (0,1)),
                ciudad            TEXT,
                envio             INTEGER,   -- 1 = sí, 0 = no
                estado            TEXT,      -- 'activo' o 'vendido'
                termino_busqueda  TEXT,
                fecha_publicacion TEXT,
                fecha_scrapeado   TEXT,
                fecha_primera_vez TEXT,      -- cuándo lo vimos por primera vez
                nuevo             INTEGER DEFAULT 1,  -- 1 = no notificado aún por Telegram
                UNIQUE(id_externo, plataforma)
            )
        """)
        conn.execute("CREATE INDEX IF NOT EXISTS idx_plataforma ON anuncios(plataforma)")
        conn.execute("CREATE INDEX IF NOT EXISTS idx_precio ON anuncios(precio)")
        conn.execute("CREATE INDEX IF NOT EXISTS idx_estado ON anuncios(estado)")
        conn.commit()
    log.info(f"✅ Base de datos lista: {DB_PATH}")


def guardar_anuncios(anuncios: list[dict]) -> tuple[int, int]:
    """
    Guarda una lista de anuncios en la BD.
    - Si el anuncio es nuevo → lo inserta y lo marca como nuevo (para Telegram)
    - Si ya existía → actualiza precio, estado y fecha de scrapeado
    Devuelve (nuevos, actualizados).
    """
    nuevos = 0
    actualizados = 0
    ahora = datetime.now().strftime("%Y-%m-%d %H:%M")

    with conectar() as conn:
        for a in anuncios:
            # Comprobar si ya existe
            existing = conn.execute(
                "SELECT id, precio FROM anuncios WHERE id_externo=? AND plataforma=?",
                (a["id_externo"], a["plataforma"])
            ).fetchone()

            if existing is None:
                # Anuncio nuevo → insertar
                conn.execute("""
                    INSERT INTO anuncios
                        (id_externo, plataforma, titulo, descripcion, precio,
                         fotos, url, ciudad, envio, estado, termino_busqueda,
                         fecha_publicacion, fecha_scrapeado, fecha_primera_vez, nuevo)
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 1)
                """, (
                    a["id_externo"], a["plataforma"], a["titulo"], a["descripcion"],
                    a["precio"], a["fotos"], a["url"], a["ciudad"],
                    1 if a["envio"] else 0, a["estado"], a["termino_busqueda"],
                    a["fecha_publicacion"], ahora, ahora
                ))
                nuevos += 1
            else:
                # Ya existe → actualizar precio y estado (puede haber cambiado)
                conn.execute("""
                    UPDATE anuncios
                    SET precio=?, estado=?, fecha_scrapeado=?
                    WHERE id_externo=? AND plataforma=?
                """, (a["precio"], a["estado"], ahora, a["id_externo"], a["plataforma"]))
                actualizados += 1

        conn.commit()

    log.info(f"💾 BD: {nuevos} nuevos, {actualizados} actualizados")
    return nuevos, actualizados


def obtener_anuncios(
    plataforma: str = None,
    precio_max: float = None,
    precio_min: float = None,
    solo_activos: bool = True,
    favorito: int = None,
    orden: str = "precio",          # 'precio', 'fecha_scrapeado', 'fecha_publicacion'
    limite: int = 200,
) -> list[dict]:
    """
    Consulta anuncios de la BD con filtros opcionales.
    Usado por el frontend (Módulo 4).
    """
    condiciones = []
    params = []

    if solo_activos:
        condiciones.append("estado = 'activo'")
    if plataforma:
        condiciones.append("plataforma = ?")
        params.append(plataforma)
    if precio_min is not None:
        condiciones.append("precio >= ?")
        params.append(precio_min)
    if precio_max is not None:
        condiciones.append("precio <= ?")
        params.append(precio_max)
    if favorito in (0, 1):
        condiciones.append("favorito = ?")
        params.append(favorito)

    where = f"WHERE {' AND '.join(condiciones)}" if condiciones else ""

    ordenes_validos = {"precio", "fecha_scrapeado", "fecha_publicacion", "titulo"}
    col_orden = orden if orden in ordenes_validos else "precio"

    sql = f"""
        SELECT * FROM anuncios
        {where}
        ORDER BY {col_orden} ASC
        LIMIT ?
    """
    params.append(limite)

    with conectar() as conn:
        rows = conn.execute(sql, params).fetchall()
        return [dict(row) for row in rows]


def obtener_no_notificados() -> list[dict]:
    """Devuelve anuncios nuevos que aún no se han notificado por Telegram."""
    with conectar() as conn:
        rows = conn.execute(
            "SELECT * FROM anuncios WHERE nuevo = 1 ORDER BY fecha_scrapeado DESC"
        ).fetchall()
        return [dict(row) for row in rows]


def marcar_notificados(ids: list[int]):
    """Marca anuncios como ya notificados por Telegram."""
    if not ids:
        return
    with conectar() as conn:
        conn.executemany(
            "UPDATE anuncios SET nuevo = 0 WHERE id = ?",
            [(i,) for i in ids]
        )
        conn.commit()


def estadisticas() -> dict:
    """Resumen rápido del estado de la BD."""
    with conectar() as conn:
        total = conn.execute("SELECT COUNT(*) FROM anuncios").fetchone()[0]
        activos = conn.execute("SELECT COUNT(*) FROM anuncios WHERE estado='activo'").fetchone()[0]
        nuevos = conn.execute("SELECT COUNT(*) FROM anuncios WHERE nuevo=1").fetchone()[0]
        precio_medio = conn.execute("SELECT AVG(precio) FROM anuncios WHERE estado='activo'").fetchone()[0]
        return {
            "total": total,
            "activos": activos,
            "vendidos": total - activos,
            "sin_notificar": nuevos,
            "precio_medio": round(precio_medio or 0, 2),
        }

def alternar_favorito(id_anuncio: int) -> bool:
    with conectar() as conn:
        anuncio = conn.execute(
            "SELECT favorito FROM anuncios WHERE id = ?",
            (id_anuncio,)
        ).fetchone()

        if anuncio is None:
            return None

        nuevo_valor = 0 if anuncio["favorito"] else 1

        conn.execute(
            "UPDATE anuncios SET favorito = ? WHERE id = ?",
            (nuevo_valor, id_anuncio)
        )
        conn.commit()

    return bool(nuevo_valor)