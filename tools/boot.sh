#!/bin/bash
# Turns "start the console in PokéHub" on or off in a mounted STORAGE partition: tools/boot.sh /mnt/r36s on|off
# It is EmulationStation's own "launch this game at startup" (global.bootgame.* in ArchR's system.cfg and its
# .backup). Leaving PokéHub (B, then A) shows EmulationStation as always.
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
C="${1:?storage root}/.config/system/configs/system.cfg"
MODE="${2:?on|off}"
[ -f "$C" ] || { echo "no existe $C"; exit 1; }
[ -e "$C.pre-boot" ] || cp -p "$C" "$C.pre-boot"
python3 -I - "$ROOT/app" "$C" "$MODE" <<'PY'
import sys
sys.path.insert(0, sys.argv[1])
import library
library.set_boot(sys.argv[2], "/storage/roms/ports/PokeHub.sh", sys.argv[3] == "on")
print("encender en PokéHub:", "sí" if library.boot_enabled(sys.argv[2], "/storage/roms/ports/PokeHub.sh") else "no")
PY
