#!/bin/bash
# Renders PokéHub off-screen with the dev data and saves one PNG per step: tools/shots.sh "down,down,r,y"
cd "$(dirname "$0")/.."
rm -rf shots && mkdir -p shots
D=devdata/roms
SDL_VIDEODRIVER=offscreen POKEHUB_SHOT=shots POKEHUB_SCRIPT="$1" \
POKEHUB_ROMS=$D POKEHUB_STATE=devdata/state.json POKEHUB_SYSTEM_CFG=devdata/cfg/system.cfg \
POKEHUB_LAUNCH=devdata/launch.json POKEHUB_BACKUPS=devdata/backups POKEHUB_ENDED=devdata/ended .venv/bin/python app/pokehub.py
echo "exit $?"
ls shots
