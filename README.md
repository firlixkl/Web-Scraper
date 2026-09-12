#  Scraper de WebSites

Busca automáticamente productos en Wallapop y Vinted.

---

##  Instalación (solo la primera vez)

**Opción A — Doble clic en Windows:**
Ejecuta el archivo `instalar.bat` haciendo doble clic.

**Opción B — Terminal manual:**
```bash
pip install playwright==1.44.0
python -m playwright install chromium
```

> ℹ️ Playwright descarga un Chrome (~150 MB). Es lo que permite evitar el bloqueo de Wallapop.

---

## 🚀 Ejecutar el scraper

```bash
python run.py
python api.py
```

---

## ⚙️ Personalizar búsquedas

Edita `config.json` con el Bloc de notas:

```json
{
  "terminos": ["reloj roto", "reloj averiado"],
  "marcas": ["seiko", "casio"],
  "precio_max": 100,
  "solo_con_envio": true,
  "distancia_km": 60
}
```

---

## 🗺️ Módulos del proyecto

| # | Módulo | Estado |
|---|--------|--------|
| 1 | Scraper Wallapop | ✅ Listo |
| 2 | Base de datos SQLite | ✅ Listo |
| 3 | Scraper Vinted | 🔜 |
| 4 | Frontend / Dashboard | ✅ Listo |
| 5 | Bot Telegram | ✅ Listo |
| 6 | Scheduler automático | 🔜 |
