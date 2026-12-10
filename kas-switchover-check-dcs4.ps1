# kas-switchover-check-dcs4.ps1 - run on DCS4 after kas-switchover-note5.ps1 (read-only on the corpus except
# migrate-counts.csv). Checks: kas.db SHA256 = Note5's, PRAGMA integrity_check = ok (opened immutable, writes
# nothing), pytest passes with the expected count, Note5 COUNT lines = DCS4 counts (7 of 7) -> migrate-counts.csv.
#   pwsh -File D:\Projects\KAS-Knowledge-Assimilation\kas-switchover-check-dcs4.ps1 [-ExpectPassed 57]
# USB mode: first copy <drive>\KAS-final\* to C:\KAS-Corpus\ROI-Investimentos\Smart-Leiloes\, then run this.
# Without migrate-final.log (kas.db copied another way): pass -Note5Hash <sha256> (or env KAS_NOTE5_SHA256) and
# -Note5Root \\NOTE5\C$\KAS-Corpus\learning for live Note5 counts; results then go to migrate-check.log.
# Exit 0 = all PASS.
param(
    [string]$Root = "C:\KAS-Corpus\ROI-Investimentos\Smart-Leiloes",
    [string]$Repo = "D:\Projects\KAS-Knowledge-Assimilation",
    [int]$ExpectPassed = 57,
    [string]$Note5Hash = $env:KAS_NOTE5_SHA256,
    [string]$Note5Root = ""
)
$ErrorActionPreference = "Stop"
$Log = Join-Path $Root "migrate-final.log"
$Db = Join-Path $Root "kas.db"
$Py = Join-Path $Repo ".venv\Scripts\python.exe"
$fail = 0
function Write-Result([string]$name, [bool]$ok, [string]$detail) {
    $line = "{0} CHECK {1} {2}: {3}" -f (Get-Date -Format "yyyy-MM-dd HH:mm:ss"), $name, $(if ($ok) { "PASS" } else { "FAIL" }), $detail
    Write-Host $line
    Add-Content -Path $Log -Value $line -Encoding UTF8
    if (-not $ok) { $script:fail++ }
}

if (-not (Test-Path $Log)) {
    if (-not $Note5Hash) { Write-Host "no ${Log}: run kas-switchover-note5.ps1 on Note5 first, or pass -Note5Hash"; exit 1 }
    $Log = Join-Path $Root "migrate-check.log"
}
if (-not (Test-Path $Db)) { Write-Host "no $Db"; exit 1 }
$text = if (Test-Path (Join-Path $Root "migrate-final.log")) { Get-Content (Join-Path $Root "migrate-final.log") } else { @() }
$refHash = if ($Note5Hash) { $Note5Hash.Trim().ToUpper() } else { $m5 = $text | Select-String 'KASDB sha256=([0-9A-F]+)' | Select-Object -Last 1; if ($m5) { $m5.Matches.Groups[1].Value } else { "" } }

# 1 hash
$h = (Get-FileHash -Path $Db -Algorithm SHA256).Hash
Write-Result "hash" ($refHash -and $h -eq $refHash) "note5=$refHash dcs4=$h"

# 2 integrity (immutable=1: no -wal/-shm created, nothing written)
$side = @("kas.db-wal", "kas.db-shm") | Where-Object { Test-Path (Join-Path $Root $_) }
Write-Result "no-wal-shm" ($side.Count -eq 0) $(if ($side) { "present: $($side -join ', ')" } else { "kas.db-wal and kas.db-shm absent" })
$uri = "file:" + ($Db -replace '\\', '/') + "?immutable=1"
$ic = & $Py -c "import sqlite3,sys; c=sqlite3.connect(sys.argv[1], uri=True); print(c.execute('PRAGMA integrity_check').fetchone()[0])" $uri 2>&1
Write-Result "integrity" ("$ic".Trim() -eq "ok") "$ic"

# 3 pytest
Push-Location $Repo
$pt = & $Py -m pytest tests -q 2>&1
$rc = $LASTEXITCODE
Pop-Location
$last = ($pt | Select-Object -Last 1) -as [string]
$passed = if ($last -match '(\d+) passed') { [int]$Matches[1] } else { 0 }
Write-Result "pytest" ($rc -eq 0 -and $passed -eq $ExpectPassed) "exit $rc, $last (expect $ExpectPassed)"

# 4 counts
$rows = @("folder,files_note5,bytes_note5,files_dcs4,bytes_dcs4,match")
$counts = @($text | Select-String '^\S+ \S+ COUNT,([^,]+),(\d+),(\d+)$')
if ($counts.Count -eq 0 -and $Note5Root -and (Test-Path $Note5Root)) {
    $counts = foreach ($f in "raw", "lessons", "repo", "media\audio", "media\frames", "media\transcripts", "media\manifest.jsonl") {
        $q = Join-Path $Note5Root $f
        $n = if (Test-Path $q -PathType Leaf) { Get-Item $q | Measure-Object Length -Sum } elseif (Test-Path $q) { Get-ChildItem $q -Recurse -File | Measure-Object Length -Sum } else { [pscustomobject]@{ Count = 0; Sum = 0 } }
        "x x COUNT,{0},{1},{2}" -f $f, $n.Count, [int64]$n.Sum | Select-String '^\S+ \S+ COUNT,([^,]+),(\d+),(\d+)$'
    }
}
$ok = 0
foreach ($c in $counts) {
    $f, $nf, $nb = $c.Matches.Groups[1].Value, [int64]$c.Matches.Groups[2].Value, [int64]$c.Matches.Groups[3].Value
    $p = Join-Path $Root $f
    if (Test-Path $p -PathType Leaf) { $m = Get-Item $p | Measure-Object Length -Sum }
    elseif (Test-Path $p) { $m = Get-ChildItem $p -Recurse -File | Measure-Object Length -Sum }
    else { $m = [pscustomobject]@{ Count = 0; Sum = 0 } }
    $match = ($m.Count -eq $nf -and [int64]$m.Sum -eq $nb)
    if ($match) { $ok++ }
    $rows += "{0},{1},{2},{3},{4},{5}" -f $f, $nf, $nb, $m.Count, [int64]$m.Sum, $match
}
$rows | Set-Content -Path (Join-Path $Root "migrate-counts.csv") -Encoding UTF8
Write-Result "counts" ($counts.Count -eq 7 -and $ok -eq 7) "$ok of $($counts.Count) match (migrate-counts.csv)"

Write-Host $(if ($fail -eq 0) { "ALL PASS" } else { "$fail check(s) FAILED" })
exit $fail
