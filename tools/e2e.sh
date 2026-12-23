#!/bin/bash
# End to end on the laptop: the port script, the hub, a fake FullDex, and back to the hub.
set -u
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
T=$(mktemp -d); trap 'rm -rf "$T"' EXIT
P="$T/roms/ports"
mkdir -p "$P/pokehub" "$P/fulldex/roms" "$P/fulldex/saves" "$T/roms/gba" "$T/shots"
cp "$ROOT/PokeHub.sh" "$P/"; cp -r "$ROOT/app/." "$P/pokehub/"
cat > "$P/fulldex/pokemon-ds-wide" <<'G'
#!/bin/bash
{ echo "cwd=$PWD"; echo "argc=$#"; printf 'arg=%s\n' "$@"; echo "kill=$(cat "$POKEHUB_KILL_FILE" 2>/dev/null)";
  echo "video=$SDL_VIDEODRIVER render=$SDL_RENDER_DRIVER"; } > "$GAME_LOG"
G
chmod +x "$P/fulldex/pokemon-ds-wide" "$P/PokeHub.sh"
"$ROOT/.venv/bin/python" -c "
import sys; sys.path.insert(0, '$ROOT/tests'); from test_library import make_nds
make_nds('$P/fulldex/roms/Pokemon - Edicion Platino (EUR).nds')"
# SDL libraries under ArchR's file names, in one folder, like /usr/lib on the console
mkdir -p "$T/lib"; SD="$ROOT/.venv/lib/python3.12/site-packages/sdl2dll/dll"
for n in libSDL2-2.0 libSDL2_ttf-2.0 libSDL2_image-2.0; do cp "$SD/$n.so" "$T/lib/$n.so.0"; done
cp "$SD"/lib*.so.* "$T/lib/" 2>/dev/null
printf 'a\n\n' > "$T/script"
echo emulationstation > "$T/kill"
PYSDL2_DLL_PATH="$T/lib" LD_LIBRARY_PATH="$T/lib" SDL_VIDEODRIVER=offscreen POKEHUB_PYTHON="$ROOT/.venv/bin/python" POKEHUB_ROMS="$T/roms" \
POKEHUB_LAUNCH="$T/launch.json" POKEHUB_ENDED="$T/ended" POKEHUB_KILL_FILE="$T/kill" \
POKEHUB_SCRIPT_FILE="$T/script" POKEHUB_SHOT="$T/shots" GAME_LOG="$T/game.log" \
  timeout 60 "$P/PokeHub.sh"
echo "port script exit: $?"
echo "--- game saw:"; cat "$T/game.log"
echo "--- kill file after: $(cat "$T/kill" 2>/dev/null || echo '(none)')"
echo "--- ended file left over: $([ -e "$T/ended" ] && echo yes || echo no)"; echo "--- state: $(grep -o "\"running\"" "$P/pokehub/state.json" || echo "no running session")"
echo "--- hub log:"; grep -v UserWarning "$P/pokehub/pokehub.log" | grep -v '^  '
