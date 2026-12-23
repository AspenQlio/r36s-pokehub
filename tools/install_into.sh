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
echo "installed into $P"
