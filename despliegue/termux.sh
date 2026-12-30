#!/data/data/com.termux/files/usr/bin/bash
# Prepara el ojeador en un Android de 64 bits, dentro de un Debian sobre Termux.
# Se ejecuta en Termux y se puede repetir: también sirve para actualizar.
#   bash termux.sh [rama]
set -euo pipefail
RAMA="${1:-main}"
CAJA=ojeador

[ "$(uname -m)" = aarch64 ] || { echo "Hace falta un Android de 64 bits." >&2; exit 1; }
command -v proot-distro >/dev/null || pkg install -y proot-distro

if ! proot-distro login "$CAJA" -- true 2>/dev/null; then
    proot-distro install debian:bookworm --name "$CAJA"
fi

# --isolated: el Debian no ve las fotos ni los archivos del móvil.
proot-distro login "$CAJA" --isolated --env RAMA="$RAMA" -- bash -euc '
    apt-get update -q
    apt-get install -y --no-install-recommends git ca-certificates python3 python3-venv chromium
    if [ -d /root/ojeador ]; then
        cd /root/ojeador
        git fetch origin "$RAMA"
        git checkout "$RAMA"
        git merge --ff-only FETCH_HEAD
    else
        git clone -b "$RAMA" https://github.com/firlixkl/Web-Scraper /root/ojeador
        cd /root/ojeador
    fi
    [ -d .venv ] || python3 -m venv .venv
    .venv/bin/pip install -q -r requirements.txt
    [ -e .env ] || cp .env.example .env
    chmod 600 .env
    [ -e config.yaml ] || cp config.ejemplo.yaml config.yaml
    mkdir -p -m 700 datos/sesiones
'

# Atajo: "ojeador estado", "ojeador probar vinted"...
cat > "$PREFIX/bin/ojeador" <<FIN
#!$PREFIX/bin/bash
exec proot-distro login $CAJA --isolated --work-dir /root/ojeador -- .venv/bin/python -m ojeador "\$@"
FIN
chmod 755 "$PREFIX/bin/ojeador"

# Arranque con el móvil. Solo actúa si está instalada la app Termux:Boot.
mkdir -p "$HOME/.termux/boot"
cat > "$HOME/.termux/boot/ojeador" <<FIN
#!$PREFIX/bin/bash
termux-wake-lock
while true; do
    "$PREFIX/bin/ojeador" servicio >> "$HOME/ojeador.log" 2>&1
    sleep 300
done
FIN
chmod 700 "$HOME/.termux/boot/ojeador"

echo "Listo. Sigue con el README, apartado \"En el móvil\"."
