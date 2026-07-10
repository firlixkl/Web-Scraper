"""
Scraper de Wallapop usando Playwright.
Estructura API confirmada: data.section.items
price = {"amount": N, "currency": "EUR"}
"""

import json
import time
import logging
from datetime import datetime
from typing import Optional

from playwright.sync_api import sync_playwright, Response

logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s")
log = logging.getLogger(__name__)


def buscar_wallapop(
    termino: str,
    precio_max: Optional[int] = None,
    solo_con_envio: bool = True,
    latitud: float = 40.4168,
    longitud: float = -3.7038,
    distancia_km: int = 60,
) -> list[dict]:

    resultados = []
    items_capturados = []

    url_busqueda = (
        f"https://es.wallapop.com/app/search"
        f"?keywords={termino.replace(' ', '+')}"
        f"&latitude={latitud}&longitude={longitud}"
        f"&distance={distancia_km * 1000}"
        f"&order_by=newest"
    )
    if precio_max:
        url_busqueda += f"&max_sale_price={precio_max}"
    if solo_con_envio:
        url_busqueda += "&shipping=true"

    log.info(f"🔍 Buscando: '{termino}'")

    with sync_playwright() as p:
        browser = p.chromium.launch(headless=True, args=["--no-sandbox"])
        context = browser.new_context(
            user_agent="Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36",
            locale="es-ES",
            timezone_id="Europe/Madrid",
            viewport={"width": 1280, "height": 800},
        )
        page = context.new_page()

        def on_response(response: Response):
            if (
                "api.wallapop.com" in response.url
                and "/search/section" in response.url
                and "next_page" not in response.url
            ):
                try:
                    data = response.json()
                    items = data.get("data", {}).get("section", {}).get("items", [])
                    if items:
                        items_capturados.extend(items)
                        log.info(f"  ✅ {len(items)} anuncios capturados")
                except Exception:
                    pass

        page.on("response", on_response)
        try:
            page.goto(url_busqueda, wait_until="networkidle", timeout=30000)
            page.wait_for_timeout(3000)
        except Exception as e:
            log.error(f"  ❌ Error: {e}")
        finally:
            browser.close()

    ids_vistos = set()
    for item in items_capturados:
        anuncio = _parsear_item(item, termino, precio_max, solo_con_envio)
        if anuncio and anuncio["id_externo"] not in ids_vistos:
            ids_vistos.add(anuncio["id_externo"])
            resultados.append(anuncio)

    log.info(f"  → {len(resultados)} anuncios válidos para '{termino}'")

    #---------------------------------------------------
    print("-" * 60)
    print(url_busqueda)
    print("-" * 60)
    for a in resultados:
        print(f"  📌 {a['titulo']}")
        print(f"     💶 {a['precio']}€  |  📍 {a['ciudad']}  |  🚚 Envío: {'Si' if a['envio'] else 'No'}")
        print(f"     🔗 {a['url']}")
        print()
    print(f"\n{'=' * 60}")

    return resultados


def _parsear_item(item: dict, termino: str, precio_max, solo_con_envio) -> Optional[dict]:
    try:
        item_id = str(item.get("id", ""))
        titulo = item.get("title", "Sin título")
        descripcion = item.get("description", "")

        # price es un dict: {"amount": 25.0, "currency": "EUR"}
        precio_raw = item.get("price", 0)
        if isinstance(precio_raw, dict):
            precio = float(precio_raw.get("amount") or precio_raw.get("value") or 0)
        else:
            precio = float(precio_raw or 0)

        if precio_max and precio > precio_max:
            return None

        # images: lista de dicts con {"id":..., "urls": {"small":..., "medium":..., "big":...}}
        fotos = []
        for img in (item.get("images") or [])[:5]:
            if isinstance(img, str) and img.startswith("http"):
                fotos.append(img)
            elif isinstance(img, dict):
                urls = img.get("urls", {})
                url_foto = (
                    urls.get("medium") or urls.get("big") or urls.get("small") or
                    img.get("medium") or img.get("large") or img.get("original") or
                    next((v for v in img.values() if isinstance(v, str) and "http" in str(v)), "")
                )
                if url_foto:
                    fotos.append(url_foto)

        # location
        loc = item.get("location") or {}
        ciudad = loc.get("city") or loc.get("postal_code") or ""

        # shipping: puede ser dict o bool
        shipping_raw = item.get("shipping")
        if isinstance(shipping_raw, bool):
            envio = shipping_raw
        elif isinstance(shipping_raw, dict):
            envio = bool(
                shipping_raw.get("allow_shipping") or
                shipping_raw.get("item_is_shippable") or
                shipping_raw.get("enabled") or
                shipping_raw.get("available")
            )
        else:
            envio = False

        # Sin envío = descartar siempre (la URL ya filtra por radio para sin envío)
        if not envio:
            return None

        # Excluir relojes que NO sean de pulsera
        EXCLUIR = [
            "pared", "mesa", "sobremesa", "pendulo", "péndulo", "cuco",
            "cucú", "abuelo", "chimenea", "mantel", "despertador",
            "carillon", "carillón", "bolsillo", "pie", "Cuadro", "Candelabro", "Rolex", 
            "Hublot", "calculadora", "estuche", 
        ]
        texto = (titulo + " " + descripcion).lower()
        if any(p in texto for p in EXCLUIR):
            return None


        slug = item.get("web_slug", item_id)
        url = f"https://es.wallapop.com/item/{slug}"

        fecha_raw = item.get("created_at") or item.get("modified_at")
        if fecha_raw:
            try:
                ts = int(fecha_raw)
                if ts > 1e10:
                    ts = ts // 1000
                fecha = datetime.utcfromtimestamp(ts).strftime("%Y-%m-%d %H:%M")
            except Exception:
                fecha = str(fecha_raw)
        else:
            fecha = datetime.now().strftime("%Y-%m-%d %H:%M")

        return {
            "id_externo": item_id,
            "plataforma": "wallapop",
            "titulo": titulo,
            "descripcion": descripcion,
            "precio": precio,
            "fotos": json.dumps(fotos),
            "url": url,
            "ciudad": ciudad,
            "envio": envio,
            "estado": "vendido" if item.get("reserved") else "activo",
            "termino_busqueda": termino,
            "fecha_publicacion": fecha,
            "fecha_scrapeado": datetime.now().strftime("%Y-%m-%d %H:%M"),
        }

    except Exception as e:
        log.warning(f"Error parseando item: {e}")
        return None


def ejecutar_busquedas(config: dict) -> list[dict]:
    terminos = config.get("terminos", [])
    marcas = config.get("marcas", [])
    precio_max = config.get("precio_max")
    solo_con_envio = config.get("solo_con_envio", True)
    distancia_km = config.get("distancia_km", 60)
    latitud = config.get("latitud", 40.4168)
    longitud = config.get("longitud", -3.7038)

    todos = []
    ids_vistos = set()

    for termino in terminos:
        for a in buscar_wallapop(termino, precio_max, solo_con_envio, latitud, longitud, distancia_km):
            if a["id_externo"] not in ids_vistos:
                ids_vistos.add(a["id_externo"])
                todos.append(a)
        time.sleep(2)

    for marca in marcas:
        for termino in terminos[:2]:
            for a in buscar_wallapop(f"{marca} {termino}", precio_max, solo_con_envio, latitud, longitud, distancia_km):
                if a["id_externo"] not in ids_vistos:
                    ids_vistos.add(a["id_externo"])
                    todos.append(a)
            time.sleep(2)

    log.info(f"\n🏁 Total: {len(todos)} anuncios únicos")
    return todos
