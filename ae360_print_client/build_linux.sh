#!/bin/bash
# AE360 Print Client - Build para Linux
# Para Windows, ejecutar este script en una máquina Windows con Python instalado

SCRIPT_DIR="$(cd "$(dirname "$0")" && pwd)"
OUTPUT_DIR="$SCRIPT_DIR/dist"
VENV_DIR="$SCRIPT_DIR/venv_ae360"

echo "============================================"
echo "AE360 Print Client - Build (Linux)"
echo "============================================"

mkdir -p "$OUTPUT_DIR/linux"

# VENV
if [ ! -d "$VENV_DIR" ]; then
    python3 -m venv "$VENV_DIR"
fi

source "$VENV_DIR/bin/activate"
pip install -q pyinstaller flask flask-socketio flask-cors gevent gevent-websocket requests pyserial pyusb

# COMPILAR
echo "Compilando..."
pyinstaller "$SCRIPT_DIR/ae360_print_client.py" \
    --onefile \
    --name AE360PrintClient \
    --distpath "$OUTPUT_DIR/linux" \
    --clean \
    --noconfirm 2>&1 | tail -3

if [ -f "$OUTPUT_DIR/linux/AE360PrintClient" ]; then
    chmod +x "$OUTPUT_DIR/linux/AE360PrintClient"
    echo ""
    echo "OK: dist/linux/AE360PrintClient ($(ls -lh "$OUTPUT_DIR/linux/AE360PrintClient" | awk '{print $5}'))"
else
    echo "ERROR"
fi

deactivate