#!/bin/bash
# Installs PokéHub on the R36S card in the laptop's reader, with ONE Windows permission prompt:
#   tools/deploy.sh               install or update PokéHub
#   tools/deploy.sh --es-mgba     ... and make mGBA EmulationStation's GBA emulator too
#   tools/deploy.sh --boot        ... and start the console in PokéHub (--no-boot: in EmulationStation again)
#   tools/deploy.sh --uninstall   remove PokéHub (the save backups stay)
#   DEPLOY_DRY=1 tools/deploy.sh  everything but writing to the card
# Windows (deploy.ps1, elevated) reads the STORAGE partition; WSL mounts that copy, installs, checks it; Windows
# then writes back only the 4 MB chunks that changed, after checking the card still holds what was read.
set -uo pipefail
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
B=/mnt/c/R36S_backup
RUN="wsl.exe -d ${DEPLOY_WSL_DISTRO:-$WSL_DISTRO_NAME} -u root -e"
MNT=/mnt/r36s
cancel() { echo "$1"; echo cancel > "$B/deploy-cancel.txt"; exit 1; }
ACTION=install; ES_MGBA=0; BOOT=""
for a in "$@"; do
  case "$a" in
    --uninstall) ACTION=uninstall ;;
    --es-mgba) ES_MGBA=1 ;;
    --boot) BOOT=on ;;
    --no-boot) BOOT=off ;;
    *) echo "uso: tools/deploy.sh [--es-mgba] [--boot|--no-boot] [--uninstall]"; exit 1 ;;
  esac
done

rm -f "$B/deploy-diff.txt" "$B/deploy-diff.tmp" "$B/deploy-cancel.txt" "$B/deploy-read.ok" "$B/deploy-done.ok" "$B/deploy-failed.txt"
errs=$(powershell.exe -NoProfile -Command "\$e=\$null; [void][System.Management.Automation.Language.Parser]::ParseFile('C:\R36S_backup\deploy.ps1',[ref]\$null,[ref]\$e); \$e.Count" | tr -d '\r')
[ "$errs" = "0" ] || { echo "deploy.ps1 has $errs parse errors"; exit 1; }
[ -n "${DEPLOY_DRY:-}" ] && disk="GL PCI-e Reader" || disk=$(powershell.exe -NoProfile -Command "(Get-Disk -Number 2 -ErrorAction SilentlyContinue).FriendlyName" | tr -d '\r')
[ "$disk" = "GL PCI-e Reader" ] || { echo "la microSD no está en el lector (disco 2: '$disk')"; exit 1; }

if [ -n "${DEPLOY_DRY:-}" ]; then
  echo "ENSAYO: usa la copia que ya está en $B/storage_work.img y no escribe en la tarjeta"
  echo ok > "$B/deploy-read.ok"
else
echo "1/4 Leyendo la partición STORAGE (acepta el aviso de Windows)..."
powershell.exe -NoProfile -Command "Start-Process powershell -Verb RunAs -ArgumentList '-NoProfile -ExecutionPolicy Bypass -File C:\R36S_backup\deploy.ps1'" || { echo "aviso de Windows cancelado"; exit 1; }
for i in $(seq 1 900); do
  [ -f "$B/deploy-read.ok" ] && break
  [ -f "$B/deploy-failed.txt" ] && { iconv -f utf-16 -t utf-8 "$B/deploy-failed.txt"; exit 1; }
  sleep 1
done
[ -f "$B/deploy-read.ok" ] || cancel "la lectura no terminó en 15 minutos"
fi

[ $ACTION = install ] && echo "2/4 Instalando en la copia..." || echo "2/4 Quitando PokéHub de la copia..."
python3 -I "$ROOT/tools/chunk_hashes.py" "$B/storage_work.img" "$B/deploy-before.txt" || cancel "hash failed"
L=$($RUN /usr/sbin/losetup -f --show "$B/storage_work.img" | tr -d '\r')
[ -n "$L" ] || cancel "losetup failed"
$RUN /usr/bin/mkdir -p "$MNT"
if ! $RUN /usr/bin/mount "$L" "$MNT"; then $RUN /usr/sbin/losetup -d "$L"; cancel "mount failed"; fi
ok=1
if [ $ACTION = install ]; then
  $RUN /bin/bash "$ROOT/tools/install_into.sh" "$MNT" || ok=0
else
  $RUN /bin/bash "$ROOT/tools/uninstall_from.sh" "$MNT" || ok=0
fi
if [ $ES_MGBA = 1 ] && [ $ok = 1 ]; then $RUN /bin/bash "$ROOT/tools/es_mgba.sh" "$MNT" || ok=0; fi
if [ $ACTION = uninstall ] && [ $ok = 1 ]; then BOOT=off; fi
if [ -n "$BOOT" ] && [ $ok = 1 ]; then $RUN /bin/bash "$ROOT/tools/boot.sh" "$MNT" "$BOOT" || ok=0; fi
if [ -n "${DEPLOY_HOOK:-}" ] && [ $ok = 1 ]; then $RUN /bin/bash "$DEPLOY_HOOK" "$MNT" || ok=0; fi
sync; $RUN /usr/bin/umount "$MNT" || ok=0
fsck=$($RUN /usr/sbin/e2fsck -fn "$L" 2>&1); echo "$fsck" | tail -1
echo "$fsck" | grep -qE 'Pass 5' && ! echo "$fsck" | grep -qiE 'fix\?|error|corrupt' || ok=0
$RUN /usr/sbin/losetup -d "$L"
[ $ok = 1 ] || cancel "la instalación o la revisión fallaron: no se escribe nada"

echo "3/4 Calculando los bloques que cambian..."
python3 -I "$ROOT/tools/chunk_hashes.py" "$B/storage_work.img" "$B/deploy-after.txt" || cancel "hash failed"
paste -d' ' "$B/deploy-before.txt" "$B/deploy-after.txt" | awk '$1!=$2{print NR-1" "$1}' > "$B/deploy-diff.tmp"
n=$(wc -l < "$B/deploy-diff.tmp")
[ "$n" -gt 0 ] || { echo "nada que escribir"; echo cancel > "$B/deploy-cancel.txt"; exit 0; }
echo "   $n bloques de 4 MB"
if [ -n "${DEPLOY_DRY:-}" ]; then mv "$B/deploy-diff.tmp" "$B/deploy-diff-dry.txt"; echo "ENSAYO terminado"; rm -f "$B/deploy-read.ok"; exit 0; fi
mv "$B/deploy-diff.tmp" "$B/deploy-diff.txt"

echo "4/4 Escribiendo y verificando..."
for i in $(seq 1 900); do
  [ -f "$B/deploy-done.ok" ] || [ -f "$B/deploy-failed.txt" ] && break
  sleep 1
done
iconv -f utf-16 -t utf-8 "$B/deploy.log" | tail -6
[ -f "$B/deploy-done.ok" ] && echo "LISTO" || { echo "FALLÓ"; exit 1; }
