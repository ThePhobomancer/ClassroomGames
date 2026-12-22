# Builds the Linux program on Ubuntu 20.04, so that it also runs on older Linux systems:
#   docker build -t gamemaker-build -f tools/linux.Dockerfile tools
#   docker run --rm -v "$PWD":/src gamemaker-build tools/build.py
FROM ubuntu:20.04
ENV DEBIAN_FRONTEND=noninteractive
RUN sed -i 's/ main restricted$/ main restricted universe/' /etc/apt/sources.list && apt-get update -q \
 && apt-get install -yq --no-install-recommends \
    python3.9 python3.9-dev python3.9-venv binutils ca-certificates fontconfig libgl1 libegl1 libglib2.0-0 \
    libdbus-1-3 libxkbcommon-x11-0 libxcb-cursor0 libxcb-icccm4 libxcb-image0 libxcb-keysyms1 libxcb-randr0 \
    libxcb-render-util0 libxcb-shape0 libxcb-sync1 libxcb-xfixes0 libxcb-xinerama0 libxcb-xkb1 libpulse0 \
    libgssapi-krb5-2 libpulse-mainloop-glib0 libasound2 libxi6 libxtst6 libxrandr2 libxdamage1 libxcomposite1 \
    libva2 libva-drm2 libva-x11-2 libvdpau1 libwayland-client0 libwayland-cursor0 libwayland-egl1 libnss3
RUN python3.9 -m venv /v && /v/bin/pip install -U pip \
 && /v/bin/pip install PySide6-Essentials==6.8.3 PySide6-Addons==6.8.3 pyinstaller
WORKDIR /src
ENTRYPOINT ["/v/bin/python"]
