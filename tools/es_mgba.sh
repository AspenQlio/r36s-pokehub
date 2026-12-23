#!/bin/bash
# Makes mGBA EmulationStation's GBA emulator too: tools/es_mgba.sh /mnt/r36s
# Sets gba.emulator/gba.core in ArchR's system.cfg and in system.cfg.backup (ArchR puts the backup back
# when system.cfg looks damaged). Other lines stay as they are; a copy goes to system.cfg.pre-mgba.
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
C="${1:?storage root}/.config/system/configs/system.cfg"
[ -f "$C" ] || { echo "no existe $C"; exit 1; }
[ -e "$C.pre-mgba" ] || cp -p "$C" "$C.pre-mgba"
python3 -I - "$ROOT/app" "$C" <<'PY'
import os, sys
sys.path.insert(0, sys.argv[1])
import library
cfg = sys.argv[2]
for p in (cfg, cfg + ".backup"):
    if os.path.exists(p):
        library.update_kv_cfg(p, {"gba.emulator": "retroarch", "gba.core": "mgba"})
        print("mGBA en", p)
PY
