#!/bin/bash
# Instala el ojeador en Kali Linux o Debian. Uso: sudo ./instalar.sh
# No activa nada: el servicio se enciende a mano (ver README).
set -euo pipefail
cd "$(dirname "$(readlink -f "$0")")"

if [ "$(id -u)" -ne 0 ] || [ -z "${SUDO_USER:-}" ] || [ "$SUDO_USER" = root ]; then
    echo "Ejecútalo con sudo desde tu usuario normal: sudo ./instalar.sh" >&2
    exit 1
fi
case "$(uname -m)" in
    x86_64|aarch64) ;;
    *) echo "Playwright no funciona en $(uname -m): hace falta un sistema de 64 bits." >&2; exit 1 ;;
esac
apt-get update -q || echo "Aviso: apt no ha podido actualizar alguna lista." >&2
# El Chromium de apt: Playwright no da soporte a Kali.
apt-get install -y python3 python3-venv chromium
if ! python3 -c 'import sys; sys.exit(sys.version_info < (3, 10))'; then
    echo "Hace falta Python 3.10 o posterior (Kali actualizado o Debian 12)." >&2
    exit 1
fi

como_usuario() { sudo -u "$SUDO_USER" "$@"; }
como_usuario python3 -m venv .venv
como_usuario .venv/bin/pip install -q -r requirements.txt -r requirements-extra.txt
[ -e .env ] || { como_usuario cp .env.example .env; chmod 600 .env; }
[ -e config.yaml ] || como_usuario cp config.ejemplo.yaml config.yaml

for f in despliegue/*.service; do
    sed -e "s|@USUARIO@|$SUDO_USER|" -e "s|@CARPETA@|$PWD|" "$f" > "/etc/systemd/system/$(basename "$f")"
done
systemctl daemon-reload
echo "Instalado. Sigue con el README: sesion, probar y activar."
