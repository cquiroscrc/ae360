#!/bin/bash
# AE360 Print Client - Build automático usando entorno virtual
# No modifica el Python del sistema

set -e

SCRIPT_DIR="$(cd "$(dirname "$0")" && pwd)"
OUTPUT_DIR="$SCRIPT_DIR/dist"
VENV_DIR="$SCRIPT_DIR/venv_ae360"

echo "============================================"
echo "AE360 Print Client - Build"
echo "============================================"

mkdir -p "$OUTPUT_DIR/linux" "$OUTPUT_DIR/windows" "$OUTPUT_DIR/macos"

# =====================
# CREAR VIRTUAL ENV
# =====================
echo "[1/6] Creando entorno virtual..."

if [ -d "$VENV_DIR" ]; then
    echo "  Usando entorno existente..."
    rm -rf "$VENV_DIR"
fi

python3 -m venv "$VENV_DIR"
source "$VENV_DIR/bin/activate"

pip install --upgrade pip

# =====================
# INSTALAR DEPENDENCIAS
# =====================
echo "[2/6] Instalando dependencias..."

pip install \
    flask flask-socketio flask-cors gevent gevent-websocket \
    pyinstaller requests pyserial pyusb 2>/dev/null || true

# =====================
# LINUX
# =====================
echo "[3/6] Compilando para Linux..."

pyinstaller "$SCRIPT_DIR/ae360_print_client.py" \
    --onefile \
    --name AE360PrintClient \
    --distpath "$OUTPUT_DIR/linux" \
    --workpath "$SCRIPT_DIR/build_linux" \
    --clean \
    --noconfirm 2>/dev/null || true

if [ -f "$OUTPUT_DIR/linux/AE360PrintClient" ]; then
    chmod +x "$OUTPUT_DIR/linux/AE360PrintClient"
    echo "  ✓ Linux: OK"
fi

# =====================
# WINDOWS (con Wine)
# =====================
echo "[4/6] Compilando para Windows..."

if ! command -v wine &> /dev/null; then
    echo "  Instalando Wine..."
    sudo apt-get update -qq
    sudo apt-get install -y -qq wine wine64 2>/dev/null || true
fi

export WINEPREFIX=/tmp/wine_ae360_build
export WINEDEBUG=-all
export WINEDLLOVERRIDE=1

if [ ! -d "$WINEPREFIX" ]; then
    wineboot --init 2>/dev/null || true
    sleep 2
fi

pyinstaller "$SCRIPT_DIR/ae360_print_client.py" \
    --onefile \
    --name AE360PrintClient \
    --distpath "$OUTPUT_DIR/windows" \
    --workpath "$SCRIPT_DIR/build_windows" \
    --clean \
    --noconfirm \
    --console=false 2>/dev/null || true

# =====================
# RESUMEN
# =====================
echo ""
echo "[5/6] Verificando archivos..."

deactivate 2>/dev/null || true

echo ""
echo "[6/6] RESULTADO:"
echo ""

echo "📦 Linux:"
if [ -f "$OUTPUT_DIR/linux/AE360PrintClient" ]; then
    echo "   ✓ dist/linux/AE360PrintClient"
    ls -lh "$OUTPUT_DIR/linux/AE360PrintClient" | awk '{print "     (" $5 ")"}'
else
    echo "   ❌ No generado"
fi

echo ""
echo "📦 Windows:"
if [ -f "$OUTPUT_DIR/windows/AE360PrintClient.exe" ]; then
    echo "   ✓ dist/windows/AE360PrintClient.exe"
    ls -lh "$OUTPUT_DIR/windows/AE360PrintClient.exe" | awk '{print "     (" $5 ")"}'
else
    echo "   ❌ Revisa errores arriba"
fi

echo ""
echo "============================================"
echo "Build completado!"
echo "============================================"