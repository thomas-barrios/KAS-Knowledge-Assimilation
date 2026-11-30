# kas-switchover-note5.ps1 - run ONCE on Note5 to hand the KAS corpus over to DCS4.
# Self-contained (no repo imports): runs from a git checkout or a USB stick, Windows PowerShell 5.1 or pwsh.
#
#   powershell -ExecutionPolicy Bypass -File <path>\kas-switchover-note5.ps1            # copy to \\DCS4\C$
#   powershell -ExecutionPolicy Bypass -File <path>\kas-switchover-note5.ps1 -Usb E:    # fallback: copy to E:\KAS-final
#
# Steps: (a) stop the queue gracefully (gpu-queue.STOP, wait <= 30 min, never kill)
#        (b) WAL checkpoint with Note5's own python; abort if kas.db-wal is still > 0 bytes
#        (c) kas.db size + SHA256 -> migrate-final.log
#        (d) copy kas.db + root evidence files (never -wal/-shm, gpu.lock, secrets)
#        (e) share mode: robocopy /E /XO the 6 corpus folders + media\manifest.jsonl; Note5 counts -> log
# Never deletes anything. No /MIR, no /PURGE.
param(
    [string]$Usb = "",
    [string]$Root = "C:\KAS-Corpus\learning",
    [string]$Share = "\\DCS4\C$\KAS-Corpus\learning",
    [int]$WaitMinutes = 30
)
$ErrorActionPreference = "Stop"
$Log = Join-Path $Root "migrate-final.log"
$Db = Join-Path $Root "kas.db"
$Wal = Join-Path $Root "kas.db-wal"
$RootFiles = @("verify-dropped.jsonl", "verify-run.log", "verify-embed.log", "gpu-queue.log", "gpu-queue.out.log",
               "gpu-queue.err.log", "gpu-describe.log", "gpu-embed.log", "END.json")
$Folders = @("raw", "lessons", "repo", "media\audio", "media\frames", "media\transcripts")

function Write-Log([string]$msg) {
    $line = "{0} {1}" -f (Get-Date -Format "yyyy-MM-dd HH:mm:ss"), $msg
    Write-Host $line
    Add-Content -Path $Log -Value $line -Encoding UTF8
}
function Stop-Run([string]$msg) { Write-Log "ABORT: $msg"; exit 1 }
function Get-QueueProcs {
    @(Get-CimInstance Win32_Process -Filter "Name like 'python%'" |
      Where-Object { $_.CommandLine -match 'gpu_queue\.py|verify_facts\.py' })
}

if (-not (Test-Path $Db)) { Write-Host "kas.db not found at $Db"; exit 1 }
Write-Log "START kas-switchover-note5 host=$env:COMPUTERNAME mode=$(if ($Usb) { "usb $Usb" } else { "share $Share" })"

if ($Usb) {
    $Dest = Join-Path ($Usb.TrimEnd('\') + '\') "KAS-final"
    New-Item -ItemType Directory -Force -Path $Dest | Out-Null
} else {
    $Dest = $Share
    if (-not (Test-Path $Dest)) { Stop-Run "$Dest not reachable (cable/share down?). Rerun with -Usb <drive>." }
}

# (a) queue must be gone; ask it to stop, never kill
$procs = Get-QueueProcs
if ($procs.Count -gt 0) {
    $stop = Join-Path $Root "gpu-queue.STOP"
    if (-not (Test-Path $stop)) { New-Item -ItemType File -Path $stop | Out-Null }
    Write-Log "queue running (pids $(($procs | ForEach-Object ProcessId) -join ',')); created gpu-queue.STOP, waiting <= $WaitMinutes min"
    $deadline = (Get-Date).AddMinutes($WaitMinutes)
    while ((Get-QueueProcs).Count -gt 0) {
        if ((Get-Date) -gt $deadline) {
            Stop-Run "queue still running after $WaitMinutes min (pids $((Get-QueueProcs | ForEach-Object ProcessId) -join ',')). Nothing copied. Rerun later; do not kill it mid-write."
        }
        Start-Sleep -Seconds 30
    }
    Write-Log "queue exited"
} else {
    Write-Log "queue not running"
}

# (b) WAL checkpoint with Note5's own python
$py = Get-Command python -ErrorAction SilentlyContinue
if (-not $py) { $py = Get-Command py -ErrorAction SilentlyContinue }
if (-not $py) { Stop-Run "no python on PATH for the WAL checkpoint" }
$tmpPy = Join-Path $env:TEMP "kas-checkpoint.py"
@"
import sqlite3, sys
c = sqlite3.connect(sys.argv[1], timeout=60)
r = c.execute('PRAGMA wal_checkpoint(TRUNCATE)').fetchone()
c.close()
print('checkpoint', r)
sys.exit(1 if r[0] != 0 else 0)
"@ | Set-Content -Path $tmpPy -Encoding ASCII
$out = & $py.Source $tmpPy $Db 2>&1
$rc = $LASTEXITCODE
Write-Log "($($py.Source)) $out"
if ($rc -ne 0) { Stop-Run "checkpoint busy or failed (exit $rc): something still has kas.db open" }
if ((Test-Path $Wal) -and ((Get-Item $Wal).Length -gt 0)) { Stop-Run "kas.db-wal is $((Get-Item $Wal).Length) bytes after checkpoint" }

# (c) size + hash
$size = (Get-Item $Db).Length
$hash = (Get-FileHash -Path $Db -Algorithm SHA256).Hash
Write-Log ("KASDB size={0} bytes ({1:N1} MB)" -f $size, ($size / 1MB))
Write-Log "KASDB sha256=$hash"

# (d) kas.db + root evidence files (never -wal/-shm, gpu.lock, STOP, secrets)
$present = @("kas.db") + @($RootFiles | Where-Object { Test-Path (Join-Path $Root $_) })
& robocopy $Root $Dest $present /Z /R:3 /W:10 /NP /LOG+:$Log | Out-Null
if ($LASTEXITCODE -ge 8) { Stop-Run "robocopy of kas.db/root files failed (exit $LASTEXITCODE)" }
Write-Log "copied $($present -join ', ') -> $Dest (robocopy exit $LASTEXITCODE)"
if ((Get-FileHash -Path (Join-Path $Dest "kas.db") -Algorithm SHA256).Hash -ne $hash) { Stop-Run "hash of copied kas.db differs" }
Write-Log "copied kas.db hash matches"

# (e) folders, newer files only (share mode); counts for the DCS4 check
foreach ($f in $Folders + @("media\manifest.jsonl")) {
    $p = Join-Path $Root $f
    if (Test-Path $p -PathType Leaf) { $m = Get-Item $p | Measure-Object Length -Sum }
    else { $m = Get-ChildItem $p -Recurse -File | Measure-Object Length -Sum }
    Write-Log ("COUNT,{0},{1},{2}" -f $f, $m.Count, [int64]$m.Sum)
}
if (-not $Usb) {
    foreach ($f in $Folders) {
        & robocopy (Join-Path $Root $f) (Join-Path $Dest $f) /E /XO /Z /R:3 /W:10 /NP /XF kas.db* /LOG+:$Log | Out-Null
        if ($LASTEXITCODE -ge 8) { Stop-Run "robocopy $f failed (exit $LASTEXITCODE)" }
        Write-Log "synced $f (robocopy exit ${LASTEXITCODE}: 0 = nothing newer, 1 = files copied)"
    }
    & robocopy (Join-Path $Root "media") (Join-Path $Dest "media") manifest.jsonl /XO /Z /R:3 /W:10 /NP /LOG+:$Log | Out-Null
    if ($LASTEXITCODE -ge 8) { Stop-Run "robocopy manifest.jsonl failed (exit $LASTEXITCODE)" }
    Write-Log "synced media\manifest.jsonl (robocopy exit $LASTEXITCODE)"
} else {
    Write-Log "usb mode: folders not copied (check on DCS4 shows whether any differ)"
}

Write-Log "DONE. On DCS4 run: pwsh -File D:\Projects\KAS-Knowledge-Assimilation\kas-switchover-check-dcs4.ps1"
Copy-Item -Path $Log -Destination (Join-Path $Dest "migrate-final.log") -Force
Write-Host "Log copied to $(Join-Path $Dest 'migrate-final.log')"
