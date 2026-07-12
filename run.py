"""
run.py — Punto de entrada principal.
Ejecuta: python run.py
"""

import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))

from scraper.wallapop import ejecutar_busquedas
from database import inicializar, guardar_anuncios, estadisticas


def cargar_config() -> dict:
    config_path = Path(__file__).parent / "config.json"
    if not config_path.exists():
        print("❌ No se encontró config.json")
        sys.exit(1)
    with open(config_path, "r", encoding="utf-8") as f:
        return json.load(f)


def main():
    print("=" * 60)
    print("  🕐 Scraper de Relojes — Wallapop")
    print("=" * 60)

    # Inicializar BD (crea la tabla si no existe)
    inicializar()

    config = cargar_config()

    print(f"\n📋 Configuración cargada:")
    print(f"   Términos: {config.get('terminos', [])}")
    print(f"   Marcas:   {config.get('marcas', [])}")
    print(f"   Excepciones: {config.get('excepciones', [])}")
    print(f"   Precio máx: {config.get('precio_max', 'sin límite')}€")
    print(f"   Solo con envío: {config.get('solo_con_envio', True)}")
    print(f"   Radio: {config.get('distancia_km', 60)} km desde Madrid\n")

    # Scraping
    resultados = ejecutar_busquedas(config)

    if not resultados:
        print("\n⚠️  No se encontraron anuncios.")
        return

    # Guardar en BD
    nuevos, actualizados = guardar_anuncios(resultados)

    # Estadísticas
    stats = estadisticas()

    print(f"\n{'=' * 60}")
    print(f"  📊 Resumen")
    print(f"{'=' * 60}")
    print(f"  Esta ejecución:  {nuevos} nuevos  |  {actualizados} actualizados")
    print(f"  Base de datos:   {stats['total']} total  |  {stats['activos']} activos  |  {stats['vendidos']} vendidos")
    print(f"  Precio medio:    {stats['precio_medio']}€")
    print(f"  Sin notificar:   {stats['sin_notificar']} (pendientes de Telegram)")
    print(f"\n👉 Siguiente paso: Módulo 3 — Scraper Vinted")


if __name__ == "__main__":
    main()
