"""
Funciones de acceso a la base de datos específicas para el bot de Telegram.
Reutiliza la conexión definida en tu db.py (misma tabla `anuncios`).

IMPORTANTE: este archivo debe vivir en la MISMA carpeta que tu db.py,
o ajusta el import de abajo a la ruta correcta de tu proyecto.
"""

import sqlite3
import sys
from pathlib import Path
from typing import Optional

# database.py vive en la carpeta padre (Web-Scraper\), un nivel por encima
# de esta carpeta (Web-Scraper\TelegramBot\). Lo añadimos al path para
# poder importarlo sin tener que mover archivos ni instalar nada.
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from database import conectar


def obtener_nuevos(limite: int = 20) -> list[sqlite3.Row]:
    """Devuelve los anuncios aún no notificados por Telegram (nuevo = 1)."""
    with conectar() as conn:
        filas = conn.execute(
            "SELECT * FROM anuncios WHERE nuevo = 1 ORDER BY fecha_scrapeado ASC LIMIT ?",
            (limite,),
        ).fetchall()
    return filas


def marcar_notificado(anuncio_id: int) -> None:
    """Marca un anuncio como ya notificado para no volver a enviarlo."""
    with conectar() as conn:
        conn.execute("UPDATE anuncios SET nuevo = 0 WHERE id = ?", (anuncio_id,))
        conn.commit()


def obtener_anuncio(anuncio_id: int) -> Optional[sqlite3.Row]:
    with conectar() as conn:
        return conn.execute(
            "SELECT * FROM anuncios WHERE id = ?", (anuncio_id,)
        ).fetchone()


def toggle_favorito(anuncio_id: int) -> Optional[int]:
    """Invierte el valor de favorito. Devuelve el nuevo valor (0/1) o None si no existe."""
    with conectar() as conn:
        actual = conn.execute(
            "SELECT favorito FROM anuncios WHERE id = ?", (anuncio_id,)
        ).fetchone()
        if actual is None:
            return None
        nuevo_valor = 0 if actual["favorito"] else 1
        conn.execute(
            "UPDATE anuncios SET favorito = ? WHERE id = ?", (nuevo_valor, anuncio_id)
        )
        conn.commit()
        return nuevo_valor


def borrar_anuncio(anuncio_id: int) -> bool:
    """Elimina el anuncio de la BBDD. Devuelve True si se borró algo."""
    with conectar() as conn:
        cur = conn.execute("DELETE FROM anuncios WHERE id = ?", (anuncio_id,))
        conn.commit()
        return cur.rowcount > 0
