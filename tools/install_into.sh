#!/bin/bash
# Installs PokéHub into a mounted STORAGE partition: tools/install_into.sh /mnt/r36s
# Only adds files under roms/ports (and one entry in the Ports gamelists); keeps the hub's state.json if there.
set -euo pipefail
SRC="$(cd "$(dirname "$0")/.." && pwd)"
S="${1:?storage root}"
P="$S/roms/ports"
[ -d "$S/roms" ] || { echo "no roms/ in $S"; exit 1; }
mkdir -p "$P/pokehub"

# app files (not the hub's own state or log)
( cd "$SRC/app" && find . -type f ! -path '*/__pycache__/*' ! -name 'state.json' ! -name 'cache.json' ! -name 'pokehub.log' ! -name '*.pyc' -print0 ) |
  while IFS= read -r -d '' f; do
    mkdir -p "$P/pokehub/$(dirname "$f")"
    cp "$SRC/app/$f" "$P/pokehub/$f"
  done
cp "$SRC/PokeHub.sh" "$P/PokeHub.sh"
chmod 755 "$P/PokeHub.sh"
chmod -R a+rwX "$P/pokehub"

# EmulationStation's Ports list: name, description and picture. roms/ports/gamelist.xml is made if missing;
# EmulationStation's own copy is only updated if it exists.
python3 - "$P/gamelist.xml" "$S/.config/emulationstation/gamelists/ports/gamelist.xml" <<'PY'
import os, sys, xml.etree.ElementTree as ET
ENTRY = ("\t<game>\n\t\t<path>./PokeHub.sh</path>\n\t\t<name>PokéHub (GBA + DS)</name>\n"
         "\t\t<desc>Los Pokémon de GBA y DS en una sola pantalla hecha para la R36S. A juega, L/R cambia de "
         "consola, Y abre los ajustes. Al salir de un juego vuelves aquí.</desc>\n"
         "\t\t<image>./pokehub/assets/pokehub-preview.png</image>\n\t</game>\n")
main, es_copy = sys.argv[1], sys.argv[2]
if not os.path.exists(main):
    with open(main, "w", encoding="utf-8") as f:
        f.write('<?xml version="1.0"?>\n<gameList>\n</gameList>\n')
for gl in (main, es_copy):
    if not os.path.exists(gl):
        continue
    with open(gl, encoding="utf-8") as f:
        t = f.read()
    if "./PokeHub.sh" in t or "</gameList>" not in t:
        continue
    with open(gl, "w", encoding="utf-8") as f:
        f.write(t.replace("</gameList>", ENTRY + "</gameList>", 1))
    ET.parse(gl)  # still valid XML, or the install stops here
    print("gamelist:", gl)
PY
# ArchR's tmpfiles.d should make these overlay workdirs; on this card it never did, so /tmp/cores stayed empty
# and RetroArch (every GBA game) found no emulator. Empty folders, harmless if they are already there.
for d in cores joypads database assets overlays shaders games; do
  mkdir -p "$S/.tmp/$d-workdir" && chmod 0777 "$S/.tmp/$d-workdir"
done

# PokéHub and the DS games it starts run at full CPU and memory speed (runemu.sh reads the per-game governor;
# the default "ondemand" also slows the memory, and FullDex ran about 3x slower).
SYS="$S/.config/system/configs/system.cfg"
for f in "$SYS" "$SYS.backup"; do
  [ -f "$f" ] || continue
  grep -q '^ports\["PokeHub.sh"\].cpugovernor=' "$f" && continue
  [ -z "$(tail -c1 "$f")" ] || echo >> "$f"
  echo 'ports["PokeHub.sh"].cpugovernor=performance' >> "$f"
done

echo "installed into $P"
