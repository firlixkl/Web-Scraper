# Ojeador

Recoge anuncios de relojes de segunda mano y guarda su evolución (precio, estado, cuándo se
venden) para entrenar modelos de predicción de precios. Uso privado y de estudio.

| Pieza | Dónde | Estado |
|---|---|---|
| Conectores (uno por mercado) | `ojeador/conectores/` | Wallapop y Vinted: falta validarlos con las webs reales. eBay: más adelante |
| Base de datos con histórico (SQLite) | `ojeador/esquema.sql` | Lista |
| Extracción de marca, referencia, año… | `ojeador/extraccion.py` | Lista: reglas o IA |
| Panel web y bot de Telegram | `api.py`, `TelegramBot/` | Listos, opcionales |
| Generador de datasets | | Siguiente fase |
| Predictor de precio y nivel del 1 al 7 | | Siguiente fase. Se entrena en otro equipo |

Está pensado para un servidor modesto: la base es un archivo y el navegador solo se abre durante
cada ciclo, con prioridad mínima y tope de memoria y procesador.

## Instalar en el servidor

Hace falta Debian 12 o posterior, de 64 bits, y unos 2 GB de disco libres.

```bash
git clone https://github.com/firlixkl/web-scraper ojeador && cd ojeador
sudo ./instalar.sh
.venv/bin/python -m ojeador ciclo     # prueba con anuncios inventados
.venv/bin/python -m ojeador estado
```

### Activar Wallapop y Vinted

1. Comprueba que lee bien cada web. Hace dos consultas y no guarda anuncios:
   `.venv/bin/python -m ojeador probar wallapop` y `… probar vinted`
2. Si los datos son correctos, en `config.yaml` pon `activo: true` en los dos y `activo: false` en
   `ejemplo`. Para empezar sin los anuncios inventados, borra antes `datos/ojeador.db`.
3. Enciende la recogida, cada 6 horas: `sudo systemctl enable --now ojeador.timer`

Para ver qué hace: `journalctl -u ojeador -f`. Para pararlo:
`sudo systemctl disable --now ojeador.timer`.

El conector lee solo el texto que ve cualquier usuario, **sin iniciar sesión** ni usar las API
internas. Si un mercado rechaza una consulta o muestra un captcha, se detiene 24 horas en ese mercado.

### Panel y bot (opcionales)

- **Panel:** `sudo systemctl enable --now ojeador-panel`. Solo se abre desde el propio servidor; desde
  otro equipo, usa `ssh -L 8000:localhost:8000 usuario@servidor` y entra en `http://localhost:8000`.
  No tiene contraseña: no lo abras a internet.
- **Bot:** rellena `TELEGRAM_BOT_TOKEN` en `.env`, enciéndelo con
  `sudo systemctl enable --now ojeador-bot`, envíale `/start`, copia el número que responde en
  `TELEGRAM_CHAT_ID` y reinícialo. Avisa de cada anuncio nuevo: con búsquedas amplias son muchos
  mensajes. "Borrar" oculta el anuncio, pero conserva su histórico.

## Órdenes

```bash
python -m ojeador ciclo               # buscar, revisar y extraer una vez (lo que hace el servidor)
python -m ojeador probar wallapop     # una consulta de muestra, sin guardar anuncios
python -m ojeador buscar wallapop     # solo una parte
python -m ojeador seguir wallapop
python -m ojeador extraer
python -m ojeador estado              # qué hay guardado
python -m ojeador importar relojes.db # traer los anuncios de la versión anterior
```

## Qué se guarda

- `anuncios`: una fila por anuncio, con su último estado.
- `capturas`: una fila por revisión. La base impide modificarlas o borrarlas.
- `extracciones`: lo leído en el texto, con su confianza. `dudoso` marca lo que no conviene usar.
- `ventas` (vista): lo vendido, con su **último precio pedido**. El precio pagado no es público.

`vendido` solo se usa si la web lo dice. Un anuncio que desaparece queda como `retirado`.
No se guardan datos del vendedor, y los teléfonos y correos escritos en el texto se tapan.

**Los datos no se suben al repositorio**, que es público: `.gitignore` excluye bases, copias y datasets.

### Copias de seguridad

Cada día se guarda una en `datos/copias` (las 7 últimas). Están en el mismo disco: cópialas también a
otro sitio. Para restaurar, para la recogida y pon la copia en lugar de `datos/ojeador.db`, borrando
antes `ojeador.db-wal` y `ojeador.db-shm`.

## Desarrollo

```bash
pip install -r requirements-dev.txt && python -m playwright install chromium
python -m pytest
```
