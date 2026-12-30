"""Acceso a datos del bot: las funciones están en database.py, en la carpeta superior."""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from database import (  # noqa: E402,F401
    alternar_favorito as toggle_favorito,
    marcar_notificado,
    obtener_anuncio,
    obtener_nuevos,
    ocultar_anuncio as borrar_anuncio,
)
