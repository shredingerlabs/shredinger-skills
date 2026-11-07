#!/bin/bash
# esptool_flash.sh — esptool with VID/PID restoration and keep-law defaults.
#
# usage: esptool_flash.sh [esptool args...]
#   esptool_flash.sh chip-id --port /dev/ttyACM0
#   esptool_flash.sh --port /dev/ttyACM0 write-flash -z 0x0 boot.bin 0x8000 partitions.bin
#   esptool_flash.sh --port /dev/ttyACM0 write-flash --flash-mode dio ...   (your own values win)
#
# On `write-flash` runs that hand-write a BOOT BUNDLE (bootloader/partitions/app),
# missing --flash-mode/--flash-freq/--flash-size default to `keep` (keep-law:
# hand-set values have truncated boot images into boot-loops). Explicit values
# are passed through untouched — when you know the board, you may override.
# For plain app-only images the keeps are inert (no bootloader involved).
#
# Env: ESP_VID/ESP_PID (hex) restore descriptors where sysfs has none — see
# esptool_vidpatch.py. --before/--after default to esptool's own (default-reset
# /hard-reset, which take the USB-JTAG reset paths when descriptors are known).
set -euo pipefail

HERE="$(cd "$(dirname "$0")" && pwd)"
WRAPPER="$HERE/esptool_vidpatch.py"
[ -x "$WRAPPER" ] || { echo "missing $WRAPPER (chmod +x?)" >&2; exit 1; }

args=("$@")
if printf '%s\n' "${args[@]}" | grep -qx 'write-flash' \
   && ! printf '%s\n' "${args[@]}" | grep -q -- '--flash-mode' \
   && ! printf '%s\n' "${args[@]}" | grep -q -- '--flash-freq' \
   && ! printf '%s\n' "${args[@]}" | grep -q -- '--flash-size'; then
  echo '# keep-law: adding --flash-mode/--flash-freq/--flash-size keep'
  args+=(--flash-mode keep --flash-freq keep --flash-size keep)
fi
if [ "$#" -eq 0 ]; then
  python3 "$WRAPPER" --help | head -20
  exit 0
fi
exec python3 "$WRAPPER" "${args[@]}"
