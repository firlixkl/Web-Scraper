# Ojeador

Sigue relojes de segunda mano desde que se publican hasta que se venden, para entrenar modelos de
predicción de precios. Uso privado y de estudio.

## Cómo funciona

```
  avisos ─────┐
  búsqueda ───┼──► cola de fichas ──► ficha ──► base de datos ──► extracción ──► (datasets, predictor)
  (otras) ────┘    primero, lo que            histórico que       marca, modelo,
                   tiene un aviso             no se borra         referencia, año
```

- **Búsqueda:** descubre anuncios nuevos en los listados.
- **Avisos:** lee el panel de la campana de Vinted (bajada de precio, vendido). Cada aviso queda
  guardado con su fecha y pone ese reloj el primero de la cola. Solo hay avisos de los artículos
  marcados como favoritos.
- **Ficha:** visita el anuncio y guarda todos sus datos. Sin avisos, vuelve cada vez con menos
  frecuencia: a las 12 horas al principio y una vez al mes a partir de los tres meses.
- **Corazones:** al visitar la ficha de un reloj a la venta le da a favorito, para recibir sus avisos.
  Hasta 100 al día, por orden de llegada y sin elegir, porque escoger por gusto sesgaría los datos. Si
  tres no se confirman en un día, deja de darlos. Se apaga con `favoritos_dia: 0`.

## Qué se puede cambiar sin tocar el código

| Quiero… | Dónde |
|---|---|
| Buscar otra cosa u otra categoría | `busquedas` en `config.yaml`: un texto o la dirección de una búsqueda con filtros |
| Recoger un dato más, o corregir uno | `campos` en `mercados/NOMBRE.yaml` |
| Dejar de recoger un dato | `campos: {ciudad: null}` en `config.yaml` |
| Cambiar el ritmo o la frecuencia | `ritmo`, `minutos_entre` y `cadencia` en `config.yaml` |
| Reconocer otro tipo de aviso | `avisos.tipos` en `mercados/NOMBRE.yaml` |
| Añadir un mercado web | un archivo nuevo en `mercados/` |

Un campo se localiza por su **etiqueta** ("Subido" → lo que hay al lado), por un **patrón** de texto o
por un **selector** CSS. Lo que no se parece a una web (una API, los avisos de un móvil) es una
función nueva en `ojeador/fuentes/`.

## Ponerlo en marcha

Hace falta Python 3.10 o posterior y Chromium. No depende de Docker ni de systemd.

```bash
pip install -r requirements.txt && python -m playwright install chromium
cp config.ejemplo.yaml config.yaml
python -m ojeador sesion vinted     # se abre una ventana: entras tú, con tu cuenta exclusiva
python -m ojeador probar vinted     # enseña lo que lee, sin guardar anuncios
```

Repite los dos últimos con `wallapop`. Si `probar` dice `NO ENCONTRADO` en algún dato, corrige ese
campo en `mercados/`. Cuando esté bien, pon `activo: true` en `config.yaml` y arranca:

```bash
python -m ojeador servicio          # rondas sin parar, una cada hora
python -m ojeador estado            # qué hay guardado y qué datos se están leyendo
```

**La sesión:** la contraseña no se guarda ni se escribe en ningún archivo. Se guarda la sesión en
`datos/sesiones/`, que da acceso a la cuenta: no la compartas. Si el equipo no tiene pantalla, inicia
sesión en tu ordenador y copia ese archivo. Cuando caduque, el registro lo indicará.

**En un Debian 12 o posterior**, `sudo ./instalar.sh` prepara todo y
`sudo systemctl enable --now ojeador` lo deja encendido.

### En el móvil (Xiaomi Mi 9T u otro Android de 64 bits)

Sin probar todavía en un móvil real. Funciona dentro de un Debian sobre Termux, sin rootear.

1. Instala desde F-Droid [Termux](https://f-droid.org/packages/com.termux/) y
   [Termux:Boot](https://f-droid.org/packages/com.termux.boot/), los dos de la misma tienda. Abre
   Termux:Boot una vez.
2. En los ajustes de Android, para las dos apps: ahorro de batería **sin restricciones** e **inicio
   automático** activado. Si no, MIUI las cierra.
3. En Termux:
   ```bash
   pkg install -y curl
   curl -fLO https://raw.githubusercontent.com/firlixkl/Web-Scraper/main/despliegue/termux.sh
   bash termux.sh
   ```
4. Inicia sesión **en un ordenador** (`python -m ojeador sesion vinted`), pasa el archivo
   `datos/sesiones/vinted.json` a las descargas del móvil y muévelo dentro:
   ```bash
   termux-setup-storage
   proot-distro copy --move ~/storage/downloads/vinted.json ojeador:/root/ojeador/datos/sesiones/vinted.json
   ojeador probar vinted
   ```
5. Activa el mercado en la configuración y reinicia el móvil para que arranque solo:
   ```bash
   proot-distro login ojeador -- sed -i '0,/activo: false/s//activo: true/' /root/ojeador/config.yaml
   ```
   La orden activa el primer mercado, Vinted. `ojeador estado` enseña cómo va, y `~/ojeador.log`, lo que hace.

Un móvil siempre enchufado desgasta la batería y puede hincharla: déjalo ventilado y revísalo.

Otras órdenes: `ronda` (una y termina), `extraer`, e `importar relojes.db` para traer los anuncios de
la versión anterior.

## Límites que respeta

- Lee solo lo que se ve en pantalla. No usa las API internas ni datos ocultos en la página.
- Espera entre consultas y tiene un tope diario por mercado.
- Si un mercado lo rechaza o muestra un captcha, para 24 horas. No lo esquiva.
- No guarda datos del vendedor, y tapa los teléfonos y correos escritos en el texto.
- **Los datos no se suben al repositorio**, que es público.

## Qué se guarda (`datos/ojeador.db`)

- `anuncios`: lo último que se sabe de cada uno.
- `observaciones`: lo visto en cada momento. La base impide modificarlo o borrarlo.
- `avisos`: cada aviso, con su texto y su fecha.
- `extracciones`: marca, modelo, referencia, año y estado, con su confianza. `dudoso` marca lo que no
  conviene usar.
- `ventas` (vista): lo vendido, con los días que tardó y el **último precio pedido**. El precio pagado
  no es público. Un anuncio que desaparece queda como `retirado`, no como vendido.

`favoritos`, en `observaciones`, ya descuenta nuestro corazón. Si un aviso trae una oferta del vendedor,
su precio queda en `mejor_oferta_vendedor`, aparte del precio público. Las ofertas que lleguen solo como
mensaje privado no se leen.

Cada día se guarda una copia en `datos/copias` (las 7 últimas), en el mismo disco.

## Panel y bot de Telegram (opcionales)

`pip install -r requirements-extra.txt`

- **Panel:** `python api.py` y entra en `http://localhost:8000`. No tiene contraseña: no lo abras a internet.
- **Bot:** copia `.env.example` a `.env`, pon `TELEGRAM_BOT_TOKEN`, ejecuta `python TelegramBot/bot.py`,
  envíale `/start` y copia el número que responde en `TELEGRAM_CHAT_ID`. Avisa de cada anuncio nuevo.

## Desarrollo

```bash
pip install -r requirements-dev.txt
python -m pytest
```
