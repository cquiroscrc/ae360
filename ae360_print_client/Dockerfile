# AE360 Print Client - Dockerfile
# Compila el cliente para las 3 plataformas usando entornos virtuales

FROM ubuntu:22.04

ENV DEBIAN_FRONTEND=noninteractive

# Instalar dependencias del sistema
RUN apt-get update -qq && apt-get install -y -qq \
    python3-venv \
    python3-full \
    wine \
    mingw-w64 \
    git \
    && rm -rf /var/lib/apt/lists/*

# Crear directorio de trabajo
WORKDIR /app

# =====================
# COMPILAR LINUX
# =====================
RUN python3 -m venv /venv_ae360 && \
    /venv_ae360/bin/pip install --upgrade pip && \
    /venv_ae360/bin/pip install flask flask-socketio flask-cors gevent gevent-websocket pyinstaller requests pyserial pyusb && \
    /venv_ae360/bin/pyinstaller ae360_print_client.py --onefile --name AE360PrintClient-Linux --distpath /output/linux --clean

# =====================
# COMPILAR WINDOWS
# =====================
RUN python3 -m venv /venv_ae360_windows && \
    /venv_ae360_windows/bin/pip install --upgrade pip && \
    /venv_ae360_windows/bin/pip install flask flask-socketio flask-cors gevent gevent-websocket pyinstaller requests && \
    export WINEPREFIX=/tmp/wine && \
    wineboot --init && \
    /venv_ae360_windows/bin/pyinstaller ae360_print_client.py --onefile --name AE360PrintClient-Windows --distpath /output/windows --clean

# OUTPUT
FROM ubuntu:22.04
COPY --from=0 /output /output

CMD ["ls", "-la", "/output"]