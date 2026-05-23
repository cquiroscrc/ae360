#!/bin/bash
# Solo Linux - más rápido y simple

SCRIPT_DIR="$(cd "$(dirname "$0")" && pwd)"
OUTPUT_DIR="$SCRIPT_DIR/dist/linux"
VENV_DIR="$SCRIPT_DIR/venv_ae360"

echo "Building for Linux..."

mkdir -p "$OUTPUT_DIR"

[ ! -d "$VENV_DIR" ] && python3 -m venv "$VENV_DIR"
source "$VENV_DIR/bin/activate"
pip install -q pyinstaller flask flask-socketio flask-cors gevent gevent-websocket requests pyserial pyusb 2>/dev/null || true

pyinstaller "$SCRIPT_DIR/ae360_print_client.py" --onefile --name AE360PrintClient --distpath "$OUTPUT_DIR" --clean

deactivate

ls -lh "$OUTPUT_DIR/"