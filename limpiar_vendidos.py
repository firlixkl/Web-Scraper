"""
Módulo 3 (extra) — Limpieza automática de anuncios vendidos/eliminados.

Recorre todos los anuncios marcados como 'activo' en la BD, visita su URL
original y comprueba si el anuncio sigue disponible. Si detecta que ha
sido vendido / retirado / eliminado por la plataforma, lo borra de la BD.

Uso:
    python limpiar_vendidos.py                # ejecuta y borra de verdad
    python limpiar_vendidos.py --dry-run       # solo simula, no borra nada
    python limpiar_vendidos.py --plataforma wallapop
    python limpiar_vendidos.py --delay 2.5     # segundos entre peticiones
    python limpiar_vendidos.py --playwright    # usa navegador headless (JS)

IMPORTANTE:
- Ajusta el import de abajo ("from bbdd import ...") al nombre real
  del archivo donde tienes el Módulo 2 (base de datos).
- Si una petición falla por red/timeout, el anuncio NO se borra: solo se
  borran los que dan una señal CLARA de que ya no existen.
"""

import argparse
import logging
import re
import time
from urllib.parse import urlparse

import requests

# --- Ajusta este import al nombre real de tu archivo del Módulo 2 ---
from database import conectar, obtener_anuncios

log = logging.getLogger(__name__)
logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")

HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
        "(KHTML, like Gecko) Chrome/124.0 Safari/537.36"
    ),
    "Accept-Language": "es-ES,es;q=0.9",
}

TIMEOUT = 12  # segundos por petición

# Palabras/frases que indican que el anuncio ya NO está disponible,
# agrupadas por plataforma (se buscan en minúsculas dentro del HTML).
MARCADORES_VENDIDO = {
    "wallapop": [
        "este producto ya no está disponible",
        "producto no disponible",
        "item not found",
        "no longer available",
    ],
    "milanuncios": [
        "este anuncio ya no está disponible",
        "anuncio no encontrado",
        "el anuncio ha sido eliminado",
    ],
    "vinted": [
        "this item is no longer available",
        "este artículo ya no está disponible",
        "member has removed this item",
    ],
    "ebay": [
        "this listing was ended",
        "this listing has been removed",
        "el vendedor ha finalizado este anuncio",
    ],
    "segundamano": [
        "anuncio no disponible",
        "este anuncio ha sido eliminado",
    ],
    # Marcadores genéricos aplicados a CUALQUIER plataforma no listada arriba
    "_generico": [
        "página no encontrada",
        "no encontrado",
        "not found",
        "ha sido eliminado",
        "ya no está disponible",
        "no longer exists",
    ],
}


def normalizar_plataforma(plataforma: str) -> str:
    return (plataforma or "").strip().lower()


def verificar_disponible_requests(url: str, plataforma: str) -> bool | None:
    """
    Comprueba con una petición HTTP simple si el anuncio sigue disponible.
    Devuelve:
        True  -> parece disponible
        False -> parece vendido / eliminado (señal clara)
        None  -> no se pudo determinar con seguridad (no se debe borrar)
    """
    try:
        resp = requests.get(url, headers=HEADERS, timeout=TIMEOUT, allow_redirects=True)
    except requests.RequestException as e:
        log.warning(f"  ⚠️  Error de red al comprobar {url}: {e}")
        return None

    # 404/410 son señales bastante fiables de que ya no existe
    if resp.status_code in (404, 410):
        return False

    if resp.status_code >= 500:
        # Error del servidor: no es fiable, no lo tomamos como "vendido"
        log.warning(f"  ⚠️  {url} devolvió {resp.status_code}, se omite")
        return None

    if resp.status_code != 200:
        log.warning(f"  ⚠️  {url} devolvió {resp.status_code}, se omite")
        return None

    html = resp.text.lower()
    clave = normalizar_plataforma(plataforma)
    marcadores = MARCADORES_VENDIDO.get(clave, []) + MARCADORES_VENDIDO["_generico"]

    for marcador in marcadores:
        if marcador in html:
            return False

    return True


def verificar_disponible_playwright(url: str, plataforma: str) -> bool | None:
    """
    Igual que la función anterior pero renderizando JavaScript primero.
    Necesario para plataformas tipo SPA (ej. Wallapop) donde el HTML
    inicial no contiene el contenido real.

    Requiere: pip install playwright && playwright install chromium
    """
    try:
        from playwright.sync_api import sync_playwright
    except ImportError:
        log.error("Playwright no está instalado. Ejecuta: pip install playwright && playwright install chromium")
        return None

    clave = normalizar_plataforma(plataforma)
    marcadores = MARCADORES_VENDIDO.get(clave, []) + MARCADORES_VENDIDO["_generico"]

    try:
        with sync_playwright() as p:
            browser = p.chromium.launch(headless=True)
            page = browser.new_page(user_agent=HEADERS["User-Agent"])
            resp = page.goto(url, timeout=TIMEOUT * 1000, wait_until="networkidle")
            status = resp.status if resp else None
            html = page.content().lower()
            browser.close()
    except Exception as e:
        log.warning(f"  ⚠️  Error con Playwright en {url}: {e}")
        return None

    if status in (404, 410):
        return False

    for marcador in marcadores:
        if marcador in html:
            return False

    return True


def eliminar_anuncio(id_anuncio: int):
    """Borra un anuncio de la BD por su id interno."""
    with conectar() as conn:
        conn.execute("DELETE FROM anuncios WHERE id = ?", (id_anuncio,))
        conn.commit()


def limpiar(plataforma_filtro: str = None, delay: float = 1.5,
            dry_run: bool = False, usar_playwright: bool = False):

    anuncios = obtener_anuncios(
        plataforma=plataforma_filtro,
        solo_activos=False, #true
        limite=100000,
    )

    log.info(f"🔍 Comprobando {len(anuncios)} anuncios activos...")

    checker = verificar_disponible_playwright if usar_playwright else verificar_disponible_requests

    borrados = 0
    revisados = 0
    omitidos = 0

    for a in anuncios:
        url = a.get("url")
        if not url:
            continue

        revisados += 1
        titulo = (a.get("titulo") or "")[:50]
        log.info(f"[{revisados}/{len(anuncios)}] {a['plataforma']} · {titulo}")

        disponible = checker(url, a["plataforma"])

        if disponible is None:
            omitidos += 1
        elif disponible is False:
            log.info(f"  ❌ Vendido/eliminado → {'(simulado) ' if dry_run else ''}borrando id={a['id']}")
            if not dry_run:
                eliminar_anuncio(a["id"])
            borrados += 1
        else:
            log.info("  ✅ Sigue disponible")

        time.sleep(delay)

    log.info(
        f"\n✅ Terminado. Revisados: {revisados} | "
        f"Borrados: {borrados} | Omitidos (sin certeza): {omitidos}"
    )


def parse_args():
    p = argparse.ArgumentParser(description="Limpia de la BD los anuncios vendidos/eliminados")
    p.add_argument("--plataforma", default=None, help="Filtrar solo una plataforma")
    p.add_argument("--delay", type=float, default=1.5, help="Segundos de espera entre peticiones")
    p.add_argument("--dry-run", action="store_true", help="Simula sin borrar nada de la BD")
    p.add_argument("--playwright", action="store_true", help="Usa navegador headless (para sitios con JS)")
    return p.parse_args()


if __name__ == "__main__":
    args = parse_args()
    limpiar(
        plataforma_filtro=args.plataforma,
        delay=args.delay,
        dry_run=args.dry_run,
        usar_playwright=args.playwright,
    )
