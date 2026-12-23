#!/bin/bash
# The port script's safety net, with a stand-in for python that fails on purpose:
#  1) crashes with the GPU (signal 11, rc 139) but works without it -> the hub opens again, drawing by software
#  2) always fails -> back to EmulationStation after the second try, no endless loop
#  3) "Apagar la consola" (exit 20) -> the power-off command runs once (a stand-in here)
set -u
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
T=$(mktemp -d); trap 'rm -rf "$T"' EXIT
P="$T/roms/ports"; mkdir -p "$P/pokehub"
cp "$ROOT/PokeHub.sh" "$P/"; chmod +x "$P/PokeHub.sh"
fail=0
for mode in gpu-crash always-fail poweroff; do
  cat > "$T/fakepy" <<F
#!/bin/bash
echo "fake hub: POKEHUB_RENDER=\${POKEHUB_RENDER:-gpu} flags=[\$1]" >&2
case "$mode" in
  gpu-crash) [ "\${POKEHUB_RENDER:-}" = software ] && exit 0 || exit 139 ;;
  always-fail) exit 1 ;;
  poweroff) exit 20 ;;
esac
F
  chmod +x "$T/fakepy"
  POKEHUB_PYTHON="$T/fakepy" POKEHUB_LAUNCH="$T/l.json" POKEHUB_ENDED="$T/e" POKEHUB_KILL_FILE="$T/k" \
    POKEHUB_POWEROFF="touch $T/off" timeout 20 "$P/PokeHub.sh"
  rc=$?
  runs=$(grep -c "fake hub" "$P/pokehub/pokehub.log")
  echo "== $mode: exit $rc, hub started $runs times"
  grep -E "^\[sh\]|fake hub" "$P/pokehub/pokehub.log" | sed 's/^/   /'
  case "$mode" in
    gpu-crash) [ "$runs" = 2 ] && grep -q "POKEHUB_RENDER=gpu flags=\[-S\]" "$P/pokehub/pokehub.log" \
                 && grep -q "POKEHUB_RENDER=software flags=\[/" "$P/pokehub/pokehub.log" || fail=1 ;;
    always-fail) [ "$runs" = 2 ] && [ $rc -ne 124 ] || fail=1 ;;
    poweroff) [ "$runs" = 1 ] && [ -f "$T/off" ] && grep -q "apagando" "$P/pokehub/pokehub.log" || fail=1 ;;
  esac
done
[ $fail = 0 ] && echo "OK" || { echo "FALLÓ"; exit 1; }
