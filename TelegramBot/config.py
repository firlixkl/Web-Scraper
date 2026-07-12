import os
from dotenv import load_dotenv

load_dotenv()

BOT_TOKEN = os.getenv("TELEGRAM_BOT_TOKEN")
CHAT_ID = os.getenv("TELEGRAM_CHAT_ID")  # se rellena tras el primer /start al bot
CHECK_INTERVAL = int(os.getenv("CHECK_INTERVAL_SECONDS", "60"))

if not BOT_TOKEN:
    raise RuntimeError(
        "Falta TELEGRAM_BOT_TOKEN en el archivo .env. "
        "Copia .env.example a .env y rellena el token que te da BotFather."
    )
