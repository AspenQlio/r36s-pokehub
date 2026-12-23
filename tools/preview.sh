#!/bin/bash
# Opens PokéHub in a window on the laptop, with the games in devdata/, and reopens it whenever
# a file in app/ changes: edit, save, look.  tools/preview.sh [scale, default 2]
# Keyboard: arrows, Enter or Z = A, X or Esc = B, A = X, Y or S = Y, C = Start, V = Select, Q / E = L / R, 1 / 3 = L2 / R2.
# Choosing a game does not start it: the terminal says what would run, and the hub opens again.
cd "$(dirname "$0")/.."
export POKEHUB_WINDOWED=1 POKEHUB_SCALE="${1:-2}"
export POKEHUB_ROMS=devdata/roms POKEHUB_SYSTEM_CFG=devdata/cfg/system.cfg
export POKEHUB_STATE=devdata/state.json POKEHUB_LAUNCH=devdata/launch.json POKEHUB_BACKUPS=devdata/backups POKEHUB_ENDED=devdata/ended
stamp() { find app -name '*.py' -newer "$1" -print -quit; }
MARK=$(mktemp); trap 'rm -f "$MARK"; kill $PID 2>/dev/null' EXIT
while true; do
  touch "$MARK"; rm -f devdata/launch.json
  .venv/bin/python app/pokehub.py 2> >(grep -v UserWarning >&2) &
  PID=$!
  while kill -0 $PID 2>/dev/null; do
    sleep 0.5
    if [ -n "$(stamp "$MARK")" ]; then echo "--- cambio en app/: reabriendo"; kill $PID; wait $PID 2>/dev/null; continue 2; fi
  done
  wait $PID; rc=$?
  if [ $rc -eq 10 ] && [ -f devdata/launch.json ]; then
    echo "--- en la consola se abriría:"; cat devdata/launch.json; echo; sleep 1
    continue
  fi
  echo "--- PokéHub cerrado (salida $rc). Ctrl+C para terminar, Enter para abrirlo de nuevo."; read -r || exit 0
done
