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
  marcados como favoritos, y el programa **no marca favoritos**: eso lo haces tú.
- **Ficha:** visita el anuncio y guarda todos sus datos. Sin avisos, vuelve cada vez con menos
  frecuencia: a las 12 horas al principio y una vez al mes a partir de los tres meses.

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

El contador de favoritos incluye el tuyo en los artículos que marques: los que tienen avisos.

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
