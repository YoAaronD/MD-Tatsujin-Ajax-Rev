#!/usr/bin/env bash
# Build a headless MAME containing only the Toaplan 1 driver, patched for testing
# (patches/mame_truxton_ajaxrev.diff): button 3 on truxton, plus a 512 KB-program clone
# "tatsujinar" matching the forked MiSTer core. Adapted from the GA9201 project.
# Runs in the cloud sandbox (no apt).
#
#   scripts/build_mame.sh        -> /opt/src/mame/tj (binary), ~35 min on 2 cores
#
# Run it through scripts/mame.sh.
set -euo pipefail
HERE="$(cd "$(dirname "$0")/.." && pwd)"
SRC=/opt/src
mkdir -p "$SRC"

# SDL2 + SDL2_ttf from source (MAME's Linux OSD needs them; no X11/audio backends)
if ! pkg-config --exists sdl2; then
    cd "$SRC"
    [ -d SDL2 ] || git clone -q --depth 1 -b release-2.30.9 https://github.com/libsdl-org/SDL SDL2
    cmake -S SDL2 -B SDL2/build -G Ninja -DCMAKE_INSTALL_PREFIX=/usr/local -DCMAKE_BUILD_TYPE=Release \
        -DSDL_SHARED=ON -DSDL_STATIC=OFF -DSDL_TEST=OFF -DSDL_X11=OFF -DSDL_WAYLAND=OFF -DSDL_KMSDRM=OFF \
        -DSDL_OPENGL=OFF -DSDL_OPENGLES=OFF -DSDL_VULKAN=OFF -DSDL_ALSA=OFF -DSDL_PULSEAUDIO=OFF \
        -DSDL_PIPEWIRE=OFF -DSDL_JACK=OFF -DSDL_SNDIO=OFF -DSDL_OSS=OFF -DSDL_DUMMYVIDEO=ON \
        -DSDL_OFFSCREEN=ON -DSDL_DUMMYAUDIO=ON -DSDL_DISKAUDIO=ON >/dev/null
    ninja -C SDL2/build >/dev/null && ninja -C SDL2/build install >/dev/null
fi
if ! pkg-config --exists SDL2_ttf; then
    cd "$SRC"
    [ -d SDL2_ttf ] || git clone -q --depth 1 -b release-2.22.0 https://github.com/libsdl-org/SDL_ttf SDL2_ttf
    cmake -S SDL2_ttf -B SDL2_ttf/build -G Ninja -DCMAKE_INSTALL_PREFIX=/usr/local -DCMAKE_BUILD_TYPE=Release \
        -DSDL2TTF_HARFBUZZ=OFF -DSDL2TTF_VENDORED=OFF -DSDL2TTF_SAMPLES=OFF >/dev/null
    ninja -C SDL2_ttf/build >/dev/null && ninja -C SDL2_ttf/build install >/dev/null
fi
# MAME links -lEGL; only the runtime libEGL.so.1 is installed
ln -sf /usr/lib/x86_64-linux-gnu/libEGL.so.1 /usr/lib/x86_64-linux-gnu/libEGL.so 2>/dev/null || true
ldconfig

# MAME source: shallow, blob-less clone (about 1.2 GB checked out)
cd "$SRC"
if [ ! -f mame/makefile ]; then
    rm -rf mame
    git clone -q --depth 1 --filter=blob:none https://github.com/mamedev/mame mame
fi
cd mame
git sparse-checkout disable 2>/dev/null || true

git apply --check "$HERE/patches/mame_truxton_ajaxrev.diff" 2>/dev/null \
    && git apply "$HERE/patches/mame_truxton_ajaxrev.diff"
make SUBTARGET=tj SOURCES=src/mame/toaplan/toaplan1.cpp NOWERROR=1 \
     NO_X11=1 NO_USE_XINPUT=1 NO_OPENGL=1 NO_USE_MIDI=1 NO_USE_PORTAUDIO=1 \
     NO_USE_PULSEAUDIO=1 NO_USE_PIPEWIRE=1 USE_QTDEBUG=0 OPTIMIZE=2 SYMBOLS=0 \
     TOOLS=0 TESTS=0 -j"$(nproc)"
ls -la tj
