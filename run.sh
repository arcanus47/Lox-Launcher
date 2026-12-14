#!/usr/bin/env bash
# Linux y macOS: prepara el entorno la primera vez y abre el launcher.
cd "$(dirname "$0")" || exit 1
if [ ! -f .venv/.listo-2.3 ]; then
    python3 -m venv --clear .venv || { echo "Instala Python 3 (Debian/Ubuntu: sudo apt install python3-venv)"; exit 1; }
    .venv/bin/python -m pip install -r requirements.txt || exit 1
    touch .venv/.listo-2.3
fi
exec .venv/bin/python LoxLauncher.py
