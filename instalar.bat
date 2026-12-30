@echo off
rem Prepara el ojeador en Windows. Se puede repetir sin perder datos ni ajustes.
cd /d "%~dp0"
python -c "import sys; sys.exit(sys.version_info < (3, 10))"
if errorlevel 1 goto sin_python
if not exist .venv python -m venv .venv || goto fallo
.venv\Scripts\python -m pip install -q -r requirements.txt -r requirements-extra.txt || goto fallo
.venv\Scripts\python -m playwright install chromium || goto fallo
if not exist config.yaml copy config.ejemplo.yaml config.yaml >nul
if not exist .env copy .env.example .env >nul
echo.
echo Instalado. Sigue con el README, paso 2.
pause
exit /b 0

:sin_python
echo Hace falta Python 3.10 o posterior: https://www.python.org/downloads/
echo Al instalarlo, marca la casilla "Add python.exe to PATH".
pause
exit /b 1

:fallo
echo.
echo La instalacion ha fallado. El motivo esta en las lineas de arriba.
pause
exit /b 1
