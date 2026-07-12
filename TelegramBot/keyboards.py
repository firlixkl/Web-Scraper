from typing import Optional

from telegram import InlineKeyboardButton, InlineKeyboardMarkup


def teclado_anuncio(
    anuncio_id: int, favorito: bool, url: Optional[str] = None
) -> InlineKeyboardMarkup:
    texto_fav = "⭐ Quitar de favoritos" if favorito else "☆ Marcar favorito"

    filas = [
        [
            InlineKeyboardButton(texto_fav, callback_data=f"fav:{anuncio_id}"),
            InlineKeyboardButton("🗑 Borrar", callback_data=f"del:{anuncio_id}"),
        ]
    ]
    if url:
        filas.append([InlineKeyboardButton("🔗 Ver anuncio", url=url)])

    return InlineKeyboardMarkup(filas)
