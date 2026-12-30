import json
import logging
from html import escape

from telegram import InputMediaPhoto
from telegram.constants import ParseMode
from telegram.ext import ContextTypes

from config import CHAT_ID
from telegram_db import obtener_nuevos, marcar_notificado
from keyboards import teclado_anuncio

log = logging.getLogger(__name__)


def _formatear_caption(anuncio) -> str:
    titulo = escape(anuncio["titulo"] or "Sin título")
    precio = anuncio["precio"]
    precio_txt = f"{precio:.0f} €" if precio is not None else "Precio no disponible"
    plataforma = anuncio["plataforma"] or ""
    ciudad = escape(anuncio["ciudad"] or "")

    lineas = [f"<b>{titulo}</b>", f"💰 {precio_txt}"]
    if plataforma:
        lineas.append(f"🏷 {plataforma}")
    if ciudad:
        lineas.append(f"📍 {ciudad}")

    return "\n".join(lineas)


async def comprobar_nuevos(context: ContextTypes.DEFAULT_TYPE) -> None:
    """Se ejecuta cada CHECK_INTERVAL segundos. Busca anuncios con nuevo=1 y los envía."""
    if not CHAT_ID:
        log.warning(
            "TELEGRAM_CHAT_ID no configurado todavía. Escribe /start al bot para obtenerlo."
        )
        return

    nuevos = obtener_nuevos()
    if not nuevos:
        return

    for anuncio in nuevos:
        try:
            await enviar_anuncio(context, anuncio)
        except Exception:
            log.exception(f"Error notificando el anuncio {anuncio['id']}")
        finally:
            # Se marca como notificado igualmente para no reintentar en bucle
            # un anuncio que dé error de forma persistente (p.ej. foto rota).
            marcar_notificado(anuncio["id"])


async def enviar_anuncio(context: ContextTypes.DEFAULT_TYPE, anuncio) -> None:
    fotos = []
    if anuncio["fotos"]:
        try:
            fotos = json.loads(anuncio["fotos"])
        except (json.JSONDecodeError, TypeError):
            fotos = []

    caption = _formatear_caption(anuncio)
    teclado = teclado_anuncio(anuncio["id"], bool(anuncio["favorito"]), anuncio["url"])

    if len(fotos) > 1:
        # Telegram no permite botones inline en un álbum (media_group),
        # así que mandamos el álbum y justo debajo un mensaje con los botones.
        media = [InputMediaPhoto(fotos[0], caption=caption, parse_mode=ParseMode.HTML)]
        media += [InputMediaPhoto(f) for f in fotos[1:10]]  # Telegram permite máx. 10
        await context.bot.send_media_group(chat_id=CHAT_ID, media=media)
        await context.bot.send_message(
            chat_id=CHAT_ID,
            text=f"Acciones para: {anuncio['titulo'] or 'este anuncio'}",
            reply_markup=teclado,
        )
    elif len(fotos) == 1:
        await context.bot.send_photo(
            chat_id=CHAT_ID,
            photo=fotos[0],
            caption=caption,
            parse_mode=ParseMode.HTML,
            reply_markup=teclado,
        )
    else:
        await context.bot.send_message(
            chat_id=CHAT_ID,
            text=caption,
            parse_mode=ParseMode.HTML,
            reply_markup=teclado,
        )
