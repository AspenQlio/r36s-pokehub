#!/bin/bash
# Removes PokéHub from a mounted STORAGE partition: tools/uninstall_from.sh /mnt/r36s
# Keeps the save backups (roms/ports/pokehub/backups) unless there are none. Touches nothing else.
set -euo pipefail
S="${1:?storage root}"
P="$S/roms/ports"
[ -d "$S/roms" ] || { echo "no roms/ in $S"; exit 1; }
rm -f "$P/PokeHub.sh"
if [ -d "$P/pokehub" ]; then
  find "$P/pokehub" -mindepth 1 -maxdepth 1 ! -name backups -exec rm -rf {} +
  if [ -d "$P/pokehub/backups" ] && [ -n "$(ls -A "$P/pokehub/backups")" ]; then
    echo "se conservan las copias de partidas en roms/ports/pokehub/backups"
  else
    rm -rf "$P/pokehub"
  fi
fi
python3 - "$P/gamelist.xml" "$S/.config/emulationstation/gamelists/ports/gamelist.xml" <<'PY'
import os, re, sys, xml.etree.ElementTree as ET
for gl in sys.argv[1:]:
    if not os.path.exists(gl):
        continue
    with open(gl, encoding="utf-8") as f:
        t = f.read()
    new = re.sub(r"[ \t]*<game>(?:(?!</game>).)*<path>\./PokeHub\.sh</path>(?:(?!</game>).)*</game>\s*\n?", "", t, flags=re.S)
    if new != t:
        with open(gl, "w", encoding="utf-8") as f:
            f.write(new)
        ET.parse(gl)
        print("gamelist:", gl)
PY
echo "PokéHub quitado de $P"
