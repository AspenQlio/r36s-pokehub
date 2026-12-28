#!/bin/bash
# PokéHub para la R36S (ArchR): los Pokémon de GBA y DS en una sola pantalla.
# Va en /storage/roms/ports junto a la carpeta "pokehub".
HERE="$(cd "$(dirname "$0")" && pwd)"
APP="$HERE/pokehub"
LOG="$APP/pokehub.log"
LAUNCH="${POKEHUB_LAUNCH:-/tmp/pokehub-launch.json}"
KILL_FILE="${POKEHUB_KILL_FILE:-/tmp/.process-kill-data}"
ENDED="${POKEHUB_ENDED:-/tmp/pokehub-ended}"   # when the game ended: the hub adds it to the play time

# ArchR corre la interfaz en sway (Wayland); la GPU (libmali) solo da OpenGL ES.
export XDG_RUNTIME_DIR="${XDG_RUNTIME_DIR:-/var/run/0-runtime-dir}"
export WAYLAND_DISPLAY="${WAYLAND_DISPLAY:-wayland-1}"
export SDL_VIDEODRIVER="${SDL_VIDEODRIVER:-wayland}"
export SDL_RENDER_DRIVER=opengles2
export PYSDL2_DLL_PATH="${PYSDL2_DLL_PATH:-/usr/lib}"
PY="${POKEHUB_PYTHON:-python3}"
# -S: without site, python starts in about half the time; PokéHub carries its own PySDL2 (app/vendor).
PYFLAGS="${POKEHUB_PYFLAGS--S}"
for f in /usr/config/SDL-GameControllerDB/gamecontrollerdb.txt \
         /storage/.config/SDL-GameControllerDB/gamecontrollerdb.txt \
         /opt/inttools/gamecontrollerdb.txt; do
  [ -f "$f" ] && export SDL_GAMECONTROLLERCONFIG_FILE="$f" && break
done

echo "=== $(date) ===" > "$LOG"
# RetroArch (GBA) loads its emulators from /tmp/cores, an overlay ArchR mounts at boot (it needs /storage/.tmp/cores-workdir).
[ -f /tmp/cores/mgba_libretro.so ] || echo "[sh] aviso: /tmp/cores no tiene mGBA; los juegos de GBA no van a abrir" >> "$LOG"
# Audio: ArchR's volume script sets the sink volume but never unmutes it, and WirePlumber restores the mute at every
# boot: a sink left muted stays silent for every game. Logged first (mute, volume, speaker/headphone path), then unmuted.
if command -v pactl >/dev/null 2>&1; then
  echo "[sh] audio: $(pactl get-sink-mute @DEFAULT_SINK@ 2>&1); $(pactl get-sink-volume @DEFAULT_SINK@ 2>&1 | head -1 | tr -s ' ' | cut -c1-80); ruta $(amixer -c 0 cget name='Playback Path' 2>/dev/null | grep ': values' | tr -s ' '); $(grep -E '^audio\.(device|volume)=' /storage/.config/system/configs/system.cfg 2>/dev/null | tr '\n' ' ')" >> "$LOG"
  pactl set-sink-mute @DEFAULT_SINK@ 0 >> "$LOG" 2>&1
fi
SOFT_TRIED=0
while true; do
  rm -f "$LAUNCH"
  POKEHUB_T_SH="${EPOCHREALTIME:-$(date +%s.%N)}" "$PY" $PYFLAGS "$APP/start.py" >> "$LOG" 2>&1
  rc=$?
  echo "[hub] salida $rc" >> "$LOG"
  # 20 = "Apagar la consola" in the exit menu: the same command EmulationStation uses.
  if [ $rc -eq 20 ]; then
    echo "[sh] apagando la consola" >> "$LOG"
    sync
    ${POKEHUB_POWEROFF:-shutdown -P -h now} >> "$LOG" 2>&1 || systemctl poweroff >> "$LOG" 2>&1
    exit 0
  fi
  # 0 = back to EmulationStation, 10 = a game was chosen. Anything else is a failure: try once more drawing
  # without the GPU (like FullDex.sh does); if that fails too, go back to EmulationStation, never a black screen.
  if [ $rc -ne 0 ] && [ $rc -ne 10 ]; then
    if [ $SOFT_TRIED = 0 ]; then
      SOFT_TRIED=1
      export POKEHUB_RENDER=software
      PYFLAGS=""                       # and the plain python start, in case -S is what failed
      echo "[sh] PokéHub falló ($rc): reintento sin GPU" >> "$LOG"
      continue
    fi
    echo "[sh] falló otra vez: vuelvo a EmulationStation" >> "$LOG"
    break
  fi
  [ $rc -eq 10 ] && [ -f "$LAUNCH" ] || break

  # Guardar el objetivo del atajo de cierre y devolverlo al terminar el juego:
  # runemu.sh lo deja en "emulationstation" al salir.
  if [ -e "$KILL_FILE" ]; then KILL_BEFORE="$(cat "$KILL_FILE")"; HAD_KILL=1; else HAD_KILL=0; fi
  "$PY" $PYFLAGS "$APP/launch.py" "$LAUNCH" >> "$LOG" 2>&1
  echo "[game] salida $?" >> "$LOG"
  date +%s > "$ENDED"
  if [ "$HAD_KILL" = 1 ]; then printf '%s\n' "$KILL_BEFORE" > "$KILL_FILE"; else rm -f "$KILL_FILE"; fi
done
