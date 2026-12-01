#!/usr/bin/env bash
# Boss kill-time run: tools/mame/boss.lua + run.lua, invulnerable, fresh config.
#   TJ_OUT=/abs/out TJ_WEAPON=0|8|16 TJ_FRAMES=110000 TJ_INPUTS=tests/start_rapid.txt \
#     [TJ_SET=tatsujinar] scripts/boss.sh ROMDIR
here="$(cd "$(dirname "$0")/.." && pwd)"
romdir="${1:-$HOME/roms}"; shift || true
tmp="$(mktemp -d)"
cat "$here/tools/mame/boss.lua" "$here/tools/mame/run.lua" > "$tmp/boss_run.lua"
TJ_INVULN=1 /opt/src/mame/tj "${TJ_SET:-truxton}" -rompath "$romdir" -cfg_directory "$tmp/cfg" \
  -nvram_directory "$tmp/nv" -video none -sound none -nothrottle -snapview native -skip_gameinfo \
  -autoboot_script "$tmp/boss_run.lua" "$@" 2>&1 | grep -v "doesn't make much sense"
rm -rf "$tmp"
