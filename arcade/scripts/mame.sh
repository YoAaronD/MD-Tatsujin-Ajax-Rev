#!/usr/bin/env bash
# Run the headless test MAME on truxton with tools/mame/run.lua; fresh config every run
# (MAME otherwise saves DIP/region changes made by the script into cfg/).
#   TJ_OUT=/abs/out TJ_FRAMES=... [TJ_SET=tatsujinar] [other TJ_* vars] scripts/mame.sh [ROMDIR] [extra mame args]
here="$(cd "$(dirname "$0")/.." && pwd)"
romdir="${1:-$HOME/roms}"; shift || true
tmp="$(mktemp -d)"
/opt/src/mame/tj "${TJ_SET:-truxton}" -rompath "$romdir" -cfg_directory "$tmp/cfg" -nvram_directory "$tmp/nv" \
  -video none -sound none -nothrottle -snapview native -skip_gameinfo \
  -autoboot_script "$here/tools/mame/run.lua" "$@" 2>&1 | grep -v "doesn't make much sense"
rm -rf "$tmp"
