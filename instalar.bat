@echo off
echo ============================================================
echo   Instalando dependencias del Scraper de Relojes
echo ============================================================
echo.

echo [1/2] Instalando libreria Playwright...
pip install playwright==1.44.0
if errorlevel 1 (
    echo ERROR: Fallo instalando playwright. Asegurate de tener Python instalado.
    pause
    exit /b 1
)

echo.
echo [2/2] Descargando navegador Chrome para Playwright...
python -m playwright install chromium
if errorlevel 1 (
    echo ERROR: Fallo descargando el navegador.
    pause
    exit /b 1
)

echo.
echo ============================================================
echo   Instalacion completada. Ahora puedes ejecutar:
echo   python run.py
echo ============================================================
pause

echo.
echo [3/3] Instalando servidor web (FastAPI)...
pip install fastapi==0.111.0 uvicorn==0.29.0
