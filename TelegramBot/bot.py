import logging

from telegram import Update
from telegram.ext import (
    Application,
    CallbackQueryHandler,
    CommandHandler,
    ContextTypes,
)

from config import BOT_TOKEN, CHECK_INTERVAL
from notifier import comprobar_nuevos
from telegram_db import toggle_favorito, borrar_anuncio, obtener_anuncio
from keyboards import teclado_anuncio

logging.basicConfig(
    format="%(asctime)s - %(name)s - %(levelname)s - %(message)s",
    level=logging.INFO,
)
log = logging.getLogger(__name__)


async def start(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    chat_id = update.effective_chat.id
    await update.message.reply_text(
        f"Bot activo ✅\nTu chat_id es: {chat_id}\n\n"
        f"Copia ese número en la variable TELEGRAM_CHAT_ID de tu archivo .env "
        f"y reinicia el bot para empezar a recibir notificaciones de relojes nuevos."
    )


async def manejar_callback(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    query = update.callback_query
    await query.answer()

    accion, anuncio_id_str = query.data.split(":")
    anuncio_id = int(anuncio_id_str)

    if accion == "fav":
        nuevo_valor = toggle_favorito(anuncio_id)
        if nuevo_valor is None:
            await query.answer("Este anuncio ya no existe.", show_alert=True)
            return
        anuncio = obtener_anuncio(anuncio_id)
        teclado = teclado_anuncio(
            anuncio_id, bool(nuevo_valor), anuncio["url"] if anuncio else None
        )
        await query.edit_message_reply_markup(reply_markup=teclado)

    elif accion == "del":
        borrado = borrar_anuncio(anuncio_id)
        if borrado:
            try:
                await query.edit_message_caption(caption="🗑 Anuncio eliminado.")
            except Exception:
                # El mensaje era de solo texto (sin foto) o sin caption
                await query.edit_message_text("🗑 Anuncio eliminado.")
        else:
            await query.answer("Ya estaba eliminado.", show_alert=True)


def main() -> None:
    app = Application.builder().token(BOT_TOKEN).build()

    app.add_handler(CommandHandler("start", start))
    app.add_handler(CallbackQueryHandler(manejar_callback))

    # Revisa la BBDD cada CHECK_INTERVAL segundos en busca de relojes nuevos
    app.job_queue.run_repeating(comprobar_nuevos, interval=CHECK_INTERVAL, first=10)

    log.info("Bot iniciado. Esperando relojes nuevos...")
    app.run_polling()


if __name__ == "__main__":
    main()
