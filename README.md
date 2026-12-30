# Ojeador de relojes

Sigue relojes de segunda mano en Vinted y Wallapop **desde que se publican hasta que se venden**, y
guarda todo lo que pasa por el camino: precio, rebajas, favoritos, visitas y días que tardan en venderse.

**Para qué sirve.** Con esos datos se entrenará un modelo que, al ver un anuncio, estime cuánto vale ese
reloj y puntúe la oferta del 1 al 7. Es un proyecto de estudio, privado y sin fines comerciales.

![Precio de un reloj desde que se publica a 130 euros hasta que se vende por 99 a los 31 días](docs/imagenes/vida.png)

> **Todas las imágenes de esta página usan datos inventados.** Salen del programa real, pero todavía no
> hay capturas con anuncios de verdad.

**Contenido:** [Cómo funciona](#cómo-funciona) · [Cómo se ve](#cómo-se-ve) ·
[En qué punto está](#en-qué-punto-está) · [Usarlo paso a paso](#usarlo-paso-a-paso) ·
[Dejarlo en el móvil](#dejarlo-en-el-móvil) · [Cambiar cosas](#cambiar-cosas-sin-programar) ·
[Límites](#límites-que-respeta) · [Si algo falla](#si-algo-falla) · [Detalles técnicos](#detalles-técnicos)

## Cómo funciona

![Seis pasos: buscar, escuchar avisos, visitar, guardar, entender y, más adelante, predecir](docs/imagenes/esquema.png)

1. **Buscar.** Mira los listados, como harías tú, y apunta los relojes que no conocía.
2. **Escuchar avisos.** Vinted avisa en la campana cuando un favorito baja de precio o se vende. El
   programa lee esos avisos y va directo a ese reloj, sin tener que repasarlos todos.
3. **Visitar.** Abre el anuncio y lee sus datos. En Vinted también le da al corazón, porque solo hay avisos
   de los favoritos. Se los da por orden de llegada y sin elegir: escoger los que gustan falsearía los datos.
4. **Guardar.** Cada visita se añade al histórico con su fecha. Lo anterior no se modifica ni se borra.
5. **Entender.** Saca del texto la marca, la referencia, el año y el estado del reloj. Si no está seguro, lo
   marca como *dudoso* para no enseñarle errores al modelo.
6. **Predecir.** Aún no existe. Necesita antes bastantes ventas reales de las que aprender.

Un anuncio nuevo se visita cada 12 horas. Con el tiempo se visita menos, hasta una vez al mes, salvo que
llegue un aviso.

## Cómo se ve

### El panel

Es una página en tu ordenador con todos los relojes guardados, incluidos los vendidos. Puedes filtrar por
precio y mercado, y marcar tus favoritos. Ese corazón es solo tuyo: no se envía a Vinted ni a Wallapop.

![Panel con filtros a la izquierda y una cuadrícula de relojes con su precio, mercado y ciudad](docs/imagenes/panel.png)

Al pulsar un reloj se abre su detalle. Si es favorito, te dice cuánto ha bajado desde que lo marcaste.

<img src="docs/imagenes/panel-detalle.png" width="600" alt="Detalle de un reloj: 285 euros, ha bajado 25 desde que se marcó">

### Lo que aprende de cada venta

![Tabla de ventas con marca, referencia, mercado, precio inicial, último precio y días hasta venderse](docs/imagenes/ventas.png)

El precio es el **último que pedía el vendedor**. Lo que se pagó de verdad no es público. Un anuncio que
desaparece sin decir "vendido" se guarda como *retirado*, no como venta.

## En qué punto está

| Parte | Estado |
|---|---|
| Buscar, visitar, leer avisos, dar corazones, guardar y extraer datos | Programado y probado con páginas simuladas |
| Leer Vinted y Wallapop reales | **Sin comprobar.** Es lo siguiente: el paso 3 de abajo |
| Panel web y bot de Telegram | Adaptados a la nueva base de datos. El bot no se ha probado con Telegram |
| Instalación en Kali Linux, Debian, Windows y el móvil | Escrita, sin probar en equipos reales |
| Preparar los datasets, entrenar el predictor y añadir eBay | Sin empezar |

## Usarlo paso a paso

Empieza en un **ordenador con pantalla**, porque hay que entrar en tu cuenta. Después se puede pasar al móvil.

Las órdenes son para **Kali Linux**, y valen igual en Debian. Para Windows y otros sistemas hay una
[nota al final](#en-windows-mac-u-otro-linux).

### 1. Instalar

Abre una terminal y escribe:

```bash
git clone -b claude/project-thread-pwy25y https://github.com/firlixkl/Web-Scraper ojeador
cd ojeador
sudo ./instalar.sh
```

Instala Python y Chromium con `apt`, prepara la carpeta y crea tu `config.yaml`. No enciende nada todavía.
Cuando el [pull request 1](https://github.com/firlixkl/Web-Scraper/pull/1) esté unido, quita
`-b claude/project-thread-pwy25y`.

### 2. Entrar en tu cuenta

En la misma carpeta, sin `sudo`:

```bash
.venv/bin/python -m ojeador sesion vinted
```

Se abre un navegador. Entra tú con la **cuenta exclusiva del proyecto**, no con la personal. Cuando estés
dentro, vuelve a la terminal y pulsa Intro. Haz lo mismo con `sesion wallapop`.

El programa no ve ni guarda la contraseña, solo la sesión abierta, en la carpeta `datos/sesiones`.
**No envíes esos archivos a nadie:** dan acceso a la cuenta.

### 3. Comprobar qué lee

```bash
.venv/bin/python -m ojeador probar vinted
```

Lee unas pocas páginas y enseña lo que ha entendido. No guarda anuncios ni da corazones.

![Resultado de la prueba: avisos, resultados de búsqueda y todos los datos de una ficha](docs/imagenes/probar.png)

- **Va bien** si los datos coinciden con lo que ves en la web.
- **Hay que corregirlo** si aparece `NO ENCONTRADO` o un dato equivocado. Se arregla en `mercados/vinted.yaml`,
  sin tocar el programa. Copia el resultado y pásalo para ajustarlo.

Repite con `probar wallapop`.

### 4. Ponerlo a trabajar

Abre `config.yaml` con un editor de texto, cambia `activo: false` por `activo: true` en el mercado que ya has
comprobado, guarda y escribe:

```bash
.venv/bin/python -m ojeador servicio
```

Hace una ronda, descansa un tiempo **al azar de entre 30 minutos y 2 horas y cuarto**, y repite. En cada descanso
dice a qué hora será la siguiente. Funciona mientras la ventana esté abierta y el equipo encendido. Para pararlo,
pulsa Ctrl+C: no se pierde nada.

Para que arranque solo al encender el ordenador, sin ventana: `sudo systemctl enable --now ojeador`.

### 5. Ver los resultados

```bash
.venv/bin/python -m ojeador estado
.venv/bin/python api.py
```

El primero da un resumen. El segundo abre el panel en <http://localhost:8000>. El panel no tiene contraseña,
así que no lo abras a internet.

![Resumen: anuncios activos y vendidos, consultas del día, avisos y porcentaje de datos leídos](docs/imagenes/estado.png)

Si un dato baja de repente al 0 %, seguramente la web ha cambiado y hay que ajustar cómo se lee.

### En Windows, Mac u otro Linux

Instala [Python](https://www.python.org/downloads/) 3.10 o posterior y descarga el
[programa en ZIP](https://github.com/firlixkl/Web-Scraper/archive/refs/heads/claude/project-thread-pwy25y.zip).

- **Windows:** al instalar Python, marca **Add python.exe to PATH**. Después haz doble clic en `instalar.bat`. En las
  órdenes, cambia `.venv/bin/python` por `.venv\Scripts\python`.
- **Mac u otro Linux:** desde la carpeta del programa:
  ```bash
  python3 -m venv .venv
  .venv/bin/pip install -r requirements.txt -r requirements-extra.txt
  .venv/bin/python -m playwright install chromium
  cp config.ejemplo.yaml config.yaml
  ```

## Dejarlo en el móvil

Para que funcione día y noche sin el ordenador. Está pensado para el Xiaomi Mi 9T y otros Android de 64 bits, y
no hace falta rootear. **Haz antes los pasos 1 a 3 en el ordenador.**

1. Instala desde F-Droid [Termux](https://f-droid.org/packages/com.termux/) y
   [Termux:Boot](https://f-droid.org/packages/com.termux.boot/), los dos de la misma tienda. Abre
   Termux:Boot una vez.
2. En los ajustes de Android, para las dos apps: ahorro de batería **sin restricciones** e **inicio
   automático** activado. Si no, Xiaomi las cierra.
3. Abre Termux y escribe:
   ```bash
   pkg install -y curl
   RAMA=claude/project-thread-pwy25y    # cuando el pull request 1 esté unido: RAMA=main
   curl -fLO https://raw.githubusercontent.com/firlixkl/Web-Scraper/$RAMA/despliegue/termux.sh
   bash termux.sh $RAMA
   ```
4. Pasa por cable el archivo `datos/sesiones/vinted.json` del ordenador a las descargas del móvil, y en Termux:
   ```bash
   termux-setup-storage
   proot-distro copy --move ~/storage/downloads/vinted.json ojeador:/root/ojeador/datos/sesiones/vinted.json
   ojeador probar vinted
   ```
5. Activa Vinted y reinicia el móvil. A partir de ahí arranca solo:
   ```bash
   proot-distro login ojeador -- sed -i '0,/activo: false/s//activo: true/' /root/ojeador/config.yaml
   ```

`ojeador estado` enseña cómo va, y el archivo `~/ojeador.log`, lo que hace. No lo dejes funcionando a la vez en
el ordenador y en el móvil: serían dos bases de datos distintas y el doble de consultas.

Un móvil siempre enchufado desgasta la batería y puede hincharla. Déjalo ventilado y revísalo.

## Cambiar cosas sin programar

| Quiero… | Dónde |
|---|---|
| Buscar otra cosa | `busquedas` en `config.yaml`: un texto, o la dirección de una búsqueda con filtros |
| Dar menos corazones, o ninguno | `favoritos_dia` en `config.yaml` (100 al día; `0` los apaga) |
| Cambiar el descanso entre rondas | `minutos_entre_rondas` en `config.yaml`: `[mínimo, máximo]` en minutos |
| Ir más despacio o visitar menos | `ritmo`, `minutos_entre` y `cadencia` en `config.yaml` |
| No recoger un dato | `campos: {ciudad: null}` dentro del mercado, en `config.yaml` |
| Recoger un dato más, o corregir uno | `campos` en `mercados/NOMBRE.yaml` |
| Reconocer otro tipo de aviso | `avisos.tipos` en `mercados/NOMBRE.yaml` |
| Añadir otro mercado web | un archivo nuevo en `mercados/` y su apartado en `config.yaml` |

Los cambios en `config.yaml` valen desde la siguiente ronda, sin reiniciar.

**Avisos en Telegram (opcional).** Pon el `TELEGRAM_BOT_TOKEN` de tu bot en el archivo `.env` (si no existe,
copia `.env.example`), ejecuta `.venv/bin/python TelegramBot/bot.py`, envíale `/start` y copia el número que responde en
`TELEGRAM_CHAT_ID`. Te avisará de cada anuncio nuevo.

## Límites que respeta

- Lee solo lo que se ve en pantalla. No usa las API internas ni datos ocultos en la página.
- Descansa entre 30 minutos y 2 horas y cuarto entre rondas, al azar.
- Espera entre 15 y 20 segundos entre páginas y no pasa de 700 al día por mercado.
- Si un mercado lo rechaza o muestra un captcha, para 24 horas. No intenta esquivarlo.
- No guarda datos del vendedor, y tapa los teléfonos y correos escritos en el texto.
- No lee los mensajes privados.
- **Los datos, las sesiones y las claves no se suben a GitHub**, porque este repositorio es público.

Aun así, un mercado puede bloquear la cuenta. Por eso conviene que sea exclusiva para esto.

## Si algo falla

| Lo que pasa | Qué hacer |
|---|---|
| `falta iniciar sesión` o `la sesión ha caducado` | Repite el paso 2. En el móvil, vuelve a pasar el archivo |
| `pide un captcha` o `respondió 403` | No insistas. El programa espera 24 horas y sigue solo |
| `NO ENCONTRADO` en la prueba | La web se escribe de otra forma: se corrige en `mercados/` |
| `Ya hay otro proceso consultando` | Ya está funcionando en otra ventana |
| El panel sale vacío | Aún no ha terminado la primera ronda, o ningún mercado tiene `activo: true` |

## Detalles técnicos

Python, Playwright con Chromium y SQLite. No necesita Docker ni un servidor.

| Carpeta | Qué hay |
|---|---|
| `ojeador/` | El programa: rondas, lectura, base de datos y extracción |
| `mercados/` | Cómo se lee cada web |
| `api.py`, `database.py`, `TelegramBot/` | Panel y bot |
| `despliegue/` | Instalación en el móvil y servicios para Kali y Debian |
| `docs/` | Imágenes de esta página y el programa que las genera |
| `datos/` | Lo que se recoge. Solo existe en tu equipo |

**Órdenes:** `sesion`, `probar`, `servicio`, `estado`, `ronda` (una sola), `extraer` (solo los textos) e
`importar relojes.db` (trae los anuncios de la versión anterior).

**Base de datos** (`datos/ojeador.db`, con copia diaria de los últimos 7 días en `datos/copias`):

- `anuncios`: lo último que se sabe de cada uno.
- `observaciones`: lo visto en cada momento. `favoritos` ya descuenta nuestro corazón.
- `avisos`: cada aviso, con su texto y su fecha.
- `extracciones`: marca, modelo, referencia, año y estado, con su confianza.
- `ventas`: lo vendido, con los días que tardó y el último precio pedido. Si el vendedor mandó una oferta
  y aparece entre los avisos, queda aparte en `mejor_oferta_vendedor`.

**Extracción.** Por defecto usa reglas gratuitas, que no reconocen el modelo y dan por dudoso lo que no lleva
referencia. Con `metodo: claude` en `config.yaml` y una `ANTHROPIC_API_KEY` en `.env`, lee los textos una IA,
con coste por anuncio.

**Pruebas:** `pip install -r requirements-dev.txt` y `python -m pytest`. Para rehacer las imágenes,
`python docs/generar_imagenes.py`.
