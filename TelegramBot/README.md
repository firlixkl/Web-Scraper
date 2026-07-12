# Bot de Telegram para notificar relojes nuevos

Este bot revisa tu base de datos `relojes.db` cada cierto tiempo, y cuando
encuentra anuncios con `nuevo = 1` (los que tu scraper acaba de insertar),
te los envía a Telegram con foto(s), título y precio, junto con dos botones:

- **☆ Marcar favorito** → pone `favorito = 1` en la BBDD (y viceversa)
- **🗑 Borrar** → elimina el anuncio de la BBDD

## 1. Archivos y dónde colocarlos

Tu proyecto real usa esta estructura (bot en una subcarpeta separada):

```
Web-Scraper/
├── database.py            <- tu archivo original (no lo toques)
├── relojes.db
└── TelegramBot/
    ├── config.py           <- nuevo
    ├── telegram_db.py      <- nuevo
    ├── keyboards.py        <- nuevo
    ├── notifier.py          <- nuevo
    ├── bot.py               <- nuevo
    ├── requirements.txt     <- nuevo
    └── .env                 <- lo creas tú en el paso 3
```

`telegram_db.py` añade automáticamente la carpeta padre (`Web-Scraper\`) al
`sys.path` antes de hacer `from database import conectar`, así que funciona
tal cual con esta estructura de carpetas sin que tengas que mover nada.
Si en el futuro renombras `database.py` o cambias la ubicación, solo hay
que tocar esa línea de import en `telegram_db.py`.

## 2. Crear el bot en Telegram

1. Abre Telegram y busca **@BotFather**.
2. Envíale `/newbot`.
3. Dale un nombre (ej: `Relojes Scraper Bot`) y un usuario que acabe en `bot`
   (ej: `relojes_scraper_bot`).
4. BotFather te devuelve un **token**, algo así:
   `123456789:AAExxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxx`
   Guárdalo, lo necesitas en el siguiente paso.

## 3. Configurar las variables de entorno

1. Copia `.env.example` y renómbralo a `.env`.
2. Pega tu token en `TELEGRAM_BOT_TOKEN`.
3. Deja `TELEGRAM_CHAT_ID` vacío por ahora (lo rellenamos en el paso 5).

## 4. Instalar dependencias

Desde la carpeta del proyecto:

```bash
pip install -r requirements.txt
```

(Recomendado usar un entorno virtual: `python -m venv venv && source venv/bin/activate` en Linux/Mac, o `venv\Scripts\activate` en Windows).

## 5. Obtener tu chat_id

1. Arranca el bot por primera vez:
   ```bash
   python bot.py
   ```
2. Abre Telegram, busca tu bot por el usuario que le pusiste, y pulsa **Start**
   (o escribe `/start`).
3. El bot te responderá con un mensaje que incluye tu `chat_id`, por ejemplo:
   `Tu chat_id es: 987654321`
4. Copia ese número en `.env`, en `TELEGRAM_CHAT_ID`.
5. Para las notificaciones, no hace falta reiniciar: el bot vuelve a leer el
   `.env` en cada arranque, así que simplemente detén el proceso (`Ctrl+C`)
   y vuelve a lanzar `python bot.py`.

## 6. Dejarlo funcionando

A partir de aquí, con el bot corriendo (`python bot.py`), cada
`CHECK_INTERVAL_SECONDS` (60 por defecto) comprobará si tu scraper ha
insertado anuncios nuevos (`nuevo = 1`) y te los enviará automáticamente.

Para tenerlo funcionando de forma permanente, tienes varias opciones:

- **Más sencillo**: dejarlo corriendo en una terminal / `tmux` / `screen`
  en tu servidor o Raspberry Pi.
- **Recomendado en Linux**: crear un servicio `systemd` que lo arranque solo
  y lo reinicie si falla. Te dejo un ejemplo:

  ```ini
  # /etc/systemd/system/relojes-bot.service
  [Unit]
  Description=Bot de Telegram - Relojes
  After=network.target

  [Service]
  Type=simple
  WorkingDirectory=/ruta/a/tu_proyecto
  ExecStart=/ruta/a/tu_proyecto/venv/bin/python bot.py
  Restart=always
  RestartSec=5

  [Install]
  WantedBy=multi-user.target
  ```

  Luego:
  ```bash
  sudo systemctl enable relojes-bot
  sudo systemctl start relojes-bot
  ```

## 7. Cómo encaja con tu scraper

No hace falta que tu scraper sepa nada de Telegram. Tal como está tu
`db.py`, cada fila nueva se inserta con `nuevo = 1` por defecto. El bot:

1. Revisa la tabla `anuncios` buscando `nuevo = 1`.
2. Envía el mensaje a Telegram (foto, título, precio, botones).
3. Pone `nuevo = 0` en esa fila para no volver a notificarla.

Así que tu scraper y el bot pueden correr como dos procesos totalmente
independientes, mirando la misma `relojes.db`.

## 8. Notas importantes

- **Formato de `fotos`**: el bot espera que la columna `fotos` sea un JSON
  con una lista de URLs, tal como indica el comentario en tu `db.py`
  (`fotos TEXT -- JSON string con lista de URLs`). Ej: `["https://...jpg", "https://...jpg"]`.
- **Álbumes**: si un anuncio tiene más de una foto, Telegram no permite
  poner los botones directamente sobre el álbum, así que el bot manda el
  álbum y justo debajo un mensaje solo con los botones de acción.
- **Varios usuarios**: tal como está montado, el bot notifica a un único
  `chat_id` (pensado para uso personal). Si en el futuro quieres que varias
  personas lo usen, se puede adaptar guardando una tabla de suscriptores.
- **Seguridad**: cualquiera que sepa el usuario de tu bot puede escribirle
  `/start` y ver un chat_id, pero no puede activar tus notificaciones a menos
  que tú pongas ese chat_id en tu `.env`. Aun así, si quieres cerrarlo del
  todo, podemos añadir una comprobación extra tipo contraseña — dímelo si te
  interesa.
