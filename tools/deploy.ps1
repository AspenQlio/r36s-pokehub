# One elevated run for a whole change to the R36S's STORAGE partition:
#  1) reads the partition into storage_work.img and writes deploy-read.ok
#  2) waits (up to 30 min) for WSL to change the image and leave deploy-diff.txt ("chunk oldmd5" lines),
#     or deploy-cancel.txt
#  3) checks every chunk on the card still has its old content, writes only the changed chunks, reads them back.
$ErrorActionPreference = "Stop"
$B = "C:\R36S_backup"
$log = "$B\deploy.log"
function L($m){ "$(Get-Date -Format HH:mm:ss) $m" | Out-File $log -Append }
"start $(Get-Date)" | Out-File $log
Remove-Item "$B\deploy-read.ok","$B\deploy-done.ok","$B\deploy-failed.txt" -ErrorAction SilentlyContinue
try {
  $d = Get-Disk -Number 2
  if ($d.FriendlyName -ne "GL PCI-e Reader" -or $d.Size -ne 31914983424) { throw "disk 2 is not the R36S card: $($d.FriendlyName) $($d.Size)" }
  [long]$OFF = 9994240L*512; [long]$PSIZE = 52339712L*512; $CH = 4MB
  $buf = New-Object byte[] $CH
  # 1) read
  $in  = New-Object IO.FileStream("\\.\PHYSICALDRIVE2", [IO.FileMode]::Open, [IO.FileAccess]::Read, [IO.FileShare]::ReadWrite)
  $out = [IO.File]::Create("$B\storage_work.img")
  [long]$done = 0; $in.Position = $OFF
  while ($done -lt $PSIZE) {
    $want = [int][Math]::Min([long]$CH, $PSIZE - $done)
    $n = $in.Read($buf, 0, $want); if ($n -le 0) { throw "short read at $done" }
    $out.Write($buf, 0, $n); $done += $n
  }
  $in.Close(); $out.Close()
  L "read $done bytes"
  "ok" | Out-File "$B\deploy-read.ok"
  # 2) wait for the change
  $deadline = (Get-Date).AddMinutes(30)
  while (-not (Test-Path "$B\deploy-diff.txt")) {
    if (Test-Path "$B\deploy-cancel.txt") { L "cancelled, nothing written"; "cancelled" | Out-File "$B\deploy-done.ok"; exit }
    if ((Get-Date) -gt $deadline) { throw "no change prepared within 30 minutes, nothing written" }
    Start-Sleep -Seconds 2
  }
  Start-Sleep -Seconds 1
  $items = Get-Content "$B\deploy-diff.txt" | Where-Object { $_ -match '^\d+ [0-9a-f]{32}$' } | ForEach-Object { $p = $_ -split ' '; [pscustomobject]@{ K = [long]$p[0]; H = $p[1] } }
  L "chunks to write: $($items.Count)"
  $md5 = [Security.Cryptography.MD5]::Create()
  function Hex($bytes){ -join ($bytes | ForEach-Object { $_.ToString("x2") }) }
  function ReadAt($s, [long]$pos, $b, [int]$n){ $s.Position = $pos; $t=0; while($t -lt $n){ $r=$s.Read($b,$t,$n-$t); if($r -le 0){throw "short read"}; $t+=$r } }
  $work = [IO.File]::OpenRead("$B\storage_work.img")
  $disk = New-Object IO.FileStream("\\.\PHYSICALDRIVE2", [IO.FileMode]::Open, [IO.FileAccess]::ReadWrite, [IO.FileShare]::ReadWrite)
  $bufW = New-Object byte[] $CH; $bufC = New-Object byte[] $CH
  # 3) check, write, verify
  foreach($it in $items){ [long]$p=$it.K*$CH; [int]$n=[Math]::Min([long]$CH,$PSIZE-$p)
    ReadAt $disk ($OFF+$p) $bufC $n
    if((Hex ($md5.ComputeHash($bufC,0,$n))) -ne $it.H){ throw "PRECHECK FAILED at chunk $($it.K): the card changed, nothing written" } }
  L "precheck ok"
  foreach($it in $items){ [long]$p=$it.K*$CH; [int]$n=[Math]::Min([long]$CH,$PSIZE-$p)
    ReadAt $work $p $bufW $n; $disk.Position = $OFF+$p; $disk.Write($bufW,0,$n) }
  $disk.Flush(); L "written"
  foreach($it in $items){ [long]$p=$it.K*$CH; [int]$n=[Math]::Min([long]$CH,$PSIZE-$p)
    ReadAt $work $p $bufW $n; ReadAt $disk ($OFF+$p) $bufC $n
    if((Hex ($md5.ComputeHash($bufW,0,$n))) -ne (Hex ($md5.ComputeHash($bufC,0,$n)))){ throw "VERIFY FAILED at chunk $($it.K)" } }
  L "verify ok"
  $disk.Close(); $work.Close()
  "ok" | Out-File "$B\deploy-done.ok"
} catch { L "ERROR: $_"; "$_" | Out-File "$B\deploy-failed.txt" }
L "done"
