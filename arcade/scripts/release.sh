#!/usr/bin/env bash
# Build the release .mra (MiSTer) and the MAME script files into arcade/release/ (commit it only for a playtester-approved build).
#   scripts/release.sh path/to/truxton.zip
set -euo pipefail
here="$(cd "$(dirname "$0")/.." && pwd)"
tmp="$(mktemp -d)"
RELEASE=1 python3 "$here/build_patch.py" "$1" "$tmp" | tail -1
mkdir -p "$here/release"
cp "$tmp/Tatsujin Ajax Rev.mra" "$here/release/"
rm -rf "$here/release/mame"; cp -r "$tmp/mame" "$here/release/mame"
rm -rf "$tmp"
echo "release/Tatsujin Ajax Rev.mra, release/mame/"
