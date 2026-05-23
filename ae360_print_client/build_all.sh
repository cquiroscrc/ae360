#!/bin/bash
# Build con Python oficial de python.org

SCRIPT_DIR="$(cd "$(dirname "$0")" && pwd)"
OUTPUT_DIR="$SCRIPT_DIR/dist"
VENV_DIR="$SCRIPT_DIR/venv_ae360"

echo "============================================"
echo "AE360 Print Client - Build"
echo "============================================"

mkdir -p "$OUTPUT_DIR/linux" "$OUTPUT_DIR/windows"

# LINUX
echo "[1/5] Compilando para Linux..."
if [ ! -d "$VENV_DIR" ]; then
    python3 -m venv "$VENV_DIR"
fi
source "$VENV_DIR/bin/activate"
pip install -q pyinstaller
pyinstaller "$SCRIPT_DIR/ae360_print_client.py" --onefile --name AE360PrintClient --distpath "$OUTPUT_DIR/linux" --clean --noconfirm 2>&1 | tail -2
[ -f "$OUTPUT_DIR/linux/AE360PrintClient" ] && chmod +x "$OUTPUT_DIR/linux/AE360PrintClient" && echo "  OK: Linux"

# WINDOWS - Python embeddable
echo "[2/5] Preparando Python Windows..."
WINE_PY=/tmp/wine_py
mkdir -p "$WINE_PY/drive_c/python"
export WINEPREFIX="$WINE_PY"
export WINEDEBUG=-all

cd /tmp
if [ ! -f python-3.11.9-embed-amd64.zip ]; then
    echo "  Descargando Python embeddable..."
    curl -sL -o python-3.11.9-embed-amd64.zip https://www.python.org/ftp/python/3.11.9/python-3.11.9-embed-amd64.zip
fi

unzip -o python-3.11.9-embed-amd64.zip -d "$WINE_PY/drive_c/python" 2>/dev/null

# Habilitar pip editando python311._pth
if [ -f "$WINE_PY/drive_c/python/python311._pth" ]; then
    echo "Lib/site-packages" >> "$WINE_PY/drive_c/python/python311._pth"
    echo "." >> "$WINE_PY/drive_c/python/python311._pth"
fi

# Descargar get-pip
cd /tmp
[ ! -f get-pip.py ] && curl -sL -o get-pip.py https://bootstrap.pypa.io/get-pip.py

# Instalar pip
echo "[3/5] Instalando pip en Wine..."
wine "$WINE_PY/drive_c/python/python.exe" /tmp/get-pip.py 2>&1 | tail -3

# Instalar dependencias
echo "[4/5] Instalando dependencias..."
wine "$WINE_PY/drive_c/python/python.exe" -m pip install flask flask-socketio flask-cors gevent gevent-websocket requests pyserial pyusb pyinstaller 2>&1 | tail -5

# Compilar
echo "[5/5] Compilando para Windows..."
cd "$SCRIPT_DIR"
wine "$WINE_PY/drive_c/python/python.exe" -m PyInstaller ae360_print_client.py --onefile --name AE360PrintClient --distpath "$OUTPUT_DIR/windows" --clean --noconfirm --console=false 2>&1 | tail -5

# Renombrar
[ -f "$OUTPUT_DIR/windows/AE360PrintClient" ] && mv "$OUTPUT_DIR/windows/AE360PrintClient" "$OUTPUT_DIR/windows/AE360PrintClient.exe"

# Resumen
deactivate 2>/dev/null || true
echo ""
echo "RESULTADO:"
echo "Linux: $([ -f "$OUTPUT_DIR/linux/AE360PrintClient" ] && ls -lh "$OUTPUT_DIR/linux/AE360PrintClient" | awk '{print $5}' || echo 'NO')"
echo "Windows:"
if [ -f "$OUTPUT_DIR/windows/AE360PrintClient.exe" ]; then
    file "$OUTPUT_DIR/windows/AE360PrintClient.exe"
fi