#!/bin/bash
# AE360 Print Client - Build para macOS
# Usa entorno virtual

set -e

SCRIPT_DIR="$(cd "$(dirname "$0")" && pwd)"
OUTPUT_DIR="$SCRIPT_DIR/dist"
VENV_DIR="$SCRIPT_DIR/venv_ae360"

echo "============================================"
echo "AE360 Print Client - Build for macOS"
echo "============================================"

mkdir -p "$OUTPUT_DIR/macos"

# =====================
# VIRTUAL ENV
# =====================
echo "[1/4] Creating virtual environment..."

rm -rf "$VENV_DIR" 2>/dev/null || true
python3 -m venv "$VENV_DIR"
source "$VENV_DIR/bin/activate"

pip install --upgrade pip
pip install \
    flask flask-socketio flask-cors gevent gevent-websocket \
    pyinstaller requests pyserial pyusb pycups 2>/dev/null || true

# =====================
# BUILD
# =====================
echo "[2/4] Building for macOS..."

if [ -f "/opt/macos-sdk/SDKMacOSX10.15.sdk" ]; then
    pyinstaller "$SCRIPT_DIR/ae360_print_client.py" \
        --onefile \
        --name AE360PrintClient \
        --distpath "$OUTPUT_DIR/macos" \
        --target-os=darwin \
        --target-arch=x86_64 \
        --clean \
        --noconfirm
else
    echo "Building for macOS (native)..."
    pyinstaller "$SCRIPT_DIR/ae360_print_client.py" \
        --onefile \
        --name AE360PrintClient \
        --distpath "$OUTPUT_DIR/macos" \
        --clean \
        --noconfirm
fi

# =====================
# RESULT
# =====================
deactivate 2>/dev/null || true

echo ""
echo "[3/4] Result:"
ls -lh "$OUTPUT_DIR/macos/" 2>/dev/null | grep -v "^total" || echo "  ❌"

echo ""
echo "[4/4] Done!"
echo "  Output: $OUTPUT_DIR/macos/AE360PrintClient"