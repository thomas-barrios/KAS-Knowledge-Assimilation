# kas-rename.ps1 - plan 04 MG-07..MG-09: rename the corpus C:\KAS-Corpus\learning -> C:\KAS-Corpus\Smart-Leiloes,
# rewrite kas.db's stored paths, patch the code paths. Stops at the first failed check. Run on DCS4 only on
# KAS-supervisor-Sofia's GO (queue stopped, browsers on 7790/7791 stopped).
#   pwsh -File kas-rename.ps1 -WhatIf   # dry run: read-only checks; MG-08 runs on a fresh backup copy in
#                                       # D:\KAS-Work\rename-dryrun; MG-09 only `git apply --check`
#   pwsh -File kas-rename.ps1           # the real run
# PLAN.md is left for a manual edit through the doc-versions skill. Note5-side paths (store_dcs4.NOTE5_CORPUS,
# kas-switchover-note5.ps1, check-dcs4 -Note5Root) name Note5's corpus, which keeps its name: allowed below.
[CmdletBinding(SupportsShouldProcess = $true)]
param(
    [string]$Old = "C:\KAS-Corpus\learning",
    [string]$NewName = "Smart-Leiloes",
    [string]$Repo = "D:\Projects\KAS-Knowledge-Assimilation",
    [string]$DryDir = "D:\KAS-Work\rename-dryrun"
)
$ErrorActionPreference = "Stop"
$New = Join-Path (Split-Path $Old -Parent) $NewName
$Py = Join-Path $Repo ".venv\Scripts\python.exe"
$Patch = Join-Path $DryDir "paths.patch"
$Dry = [bool]$WhatIfPreference
$WhatIfPreference = $false  # from here: $Dry gates every live change; log and dry-run files are always written
$t0 = Get-Date
New-Item -ItemType Directory -Force $DryDir | Out-Null
$Log = Join-Path $DryDir ("kas-rename-{0}.log" -f $(if ($Dry) { "whatif" } else { "run" }))

function Write-Step([string]$m) { $l = "{0} +{1,5:0.0}s {2}" -f (Get-Date -Format "HH:mm:ss"), ((Get-Date) - $t0).TotalSeconds, $m; Write-Host $l; Add-Content $Log $l }
function Assert-Check([bool]$ok, [string]$name, [string]$detail, [switch]$Soft) {
    Write-Step ("CHECK {0} {1}: {2}" -f $name, $(if ($ok) { "PASS" } else { "FAIL" }), $detail)
    if (-not $ok -and $Soft -and $Dry) { Write-Step "  (whatif: a real run would STOP here; continuing the dry run)"; return }
    if (-not $ok) { Write-Step "STOP at $name (nothing after this step ran)"; exit 1 }
}
function Get-Counts([string]$root) {
    $rows = foreach ($x in Get-ChildItem $root -Directory -Force) {
        $m = Get-ChildItem $x.FullName -Recurse -File -Force | Measure-Object Length -Sum
        "{0},{1},{2}" -f $x.Name, $m.Count, [int64]$m.Sum
    }
    $m = Get-ChildItem $root -File -Force | Where-Object Name -notlike "migrate-counts-rename*" | Measure-Object Length -Sum
    @($rows) + ("(root files),{0},{1}" -f $m.Count, [int64]$m.Sum)
}
function Invoke-Py([string]$code, [string[]]$a) {
    $f = Join-Path $DryDir "kas-rename-step.py"; Set-Content $f $code -Encoding UTF8
    $out = & $Py $f @a 2>&1; $rc = $LASTEXITCODE; $out | ForEach-Object { Write-Step "  $_" }; return $rc
}
function Get-PytestCount { # one file at a time, 40 s limit and up to 3 tries per file: test_gpu_queue's end-chain test hangs about 1 run in 3 (flaky, not path related)
    Push-Location $Repo; $sum = 0
    foreach ($f in Get-ChildItem tests -Filter 'test_*.py') {
        $done = $false
        foreach ($try in 1..3) {
            $of = Join-Path $DryDir "pytest-one.txt"
            $p = Start-Process $Py -ArgumentList '-m', 'pytest', $f.FullName, '-q' -PassThru -NoNewWindow -RedirectStandardOutput $of
            if (-not $p.WaitForExit(40000)) { Stop-Process -Id $p.Id -Force -ErrorAction SilentlyContinue; Write-Step "  pytest $($f.Name) hung (try $try), killed"; continue }
            $last = [string](Get-Content $of | Select-Object -Last 1)
            if ($p.ExitCode -eq 0 -and $last -match '(\d+) passed') { $sum += [int]$Matches[1] } elseif ($p.ExitCode -ne 5) { Pop-Location; return -1 }
            $done = $true; break
        }
        if (-not $done) { Pop-Location; return -1 }
    }
    Pop-Location; $sum }
function Get-QueueStatus([string]$corpus) { $env:KAS_CORPUS = $corpus; try { (& $Py (Join-Path $Repo "kas\gpu_queue.py") --status 2>&1) -join "`n" } finally { Remove-Item Env:KAS_CORPUS } }

Write-Step "START kas-rename $(if ($Dry) { 'WHATIF (dry run)' } else { 'REAL RUN' }) $Old -> $New"

# 0 preflight (read-only)
$q = @(Get-CimInstance Win32_Process -Filter "Name like 'python%'" | Where-Object { $_.CommandLine -match 'gpu_queue\.py|describe_course\.py|verify_facts\.py|embed\.py|browse\.py' })
Assert-Check ($q.Count -eq 0) "no-queue-or-browser" "$($q.Count) python process(es): $(($q | ForEach-Object { "$($_.ProcessId)" }) -join ',')" -Soft
Assert-Check (-not (Test-Path (Join-Path $Old "gpu.lock"))) "no-gpu.lock" (Join-Path $Old "gpu.lock") -Soft
Assert-Check (-not (Test-Path (Join-Path $Old "gpu.hold"))) "no-gpu.hold" (Join-Path $Old "gpu.hold") -Soft
Assert-Check ((Test-Path $Old) -and -not (Test-Path $New)) "paths" "old exists, new absent"
$db = Join-Path $Old "kas.db"
if (-not $Dry) {
    try { [IO.File]::Move($db, "$db.renametest"); [IO.File]::Move("$db.renametest", $db); $free = $true } catch { $free = $false }
    Assert-Check $free "kas.db-not-open" "rename to itself"
}
$testsBefore = Get-PytestCount
Assert-Check ($testsBefore -gt 0) "pytest-before" "$testsBefore passed"
$statusBefore = Get-QueueStatus $Old
Write-Step "gpu_queue --status before: $($statusBefore.Length) chars"

# MG-07 rename
$pre = Get-Counts $Old
$pre | Set-Content (Join-Path $DryDir "migrate-counts-rename-pre.csv")
if (-not $Dry) {
    Move-Item -LiteralPath $Old -Destination $New
    $post = Get-Counts $New
    $csv = @("folder,files_before,bytes_before,files_after,bytes_after,match")
    $ok = $pre.Count -eq $post.Count
    for ($i = 0; $i -lt $pre.Count; $i++) { $a = $pre[$i] -split ','; $b = $post[$i] -split ','; $m = ($pre[$i] -eq $post[$i]); $ok = $ok -and $m; $csv += "{0},{1},{2},{3},{4},{5}" -f $a[0], $a[1], $a[2], $b[1], $b[2], $m }
    $csv | Set-Content (Join-Path $New "migrate-counts-rename.csv")
    Assert-Check ($ok -and -not (Test-Path $Old)) "MG-07" "$($pre.Count) folders, counts equal, old path gone"
    $db = Join-Path $New "kas.db"
} else { Write-Step "WHATIF MG-07 skipped the move ($($pre.Count) folder rows counted)" }

# MG-08 db paths (dry run: on a fresh backup copy)
$mg08 = @'
import os, sqlite3, sys
src, target, dry = sys.argv[1], sys.argv[2], sys.argv[3] == "1"
F = {"bs": "KAS-Corpus\\learning", "json": "KAS-Corpus\\\\learning", "fwd": "KAS-Corpus/learning"}
C = [("items", "local_path"), ("items", "repo_path"), ("items", "extra"), ("blobs", "repo_path")]
s = sqlite3.connect(f"file:{src}?mode=ro", uri=True); d = sqlite3.connect(target); s.backup(d); s.close(); d.close()
print(f"backup -> {target}")
work = target if dry else src
con = sqlite3.connect(work, isolation_level=None)
def counts(): return {f"{t}.{c}.{k}": con.execute(f"SELECT COUNT(*) FROM {t} WHERE instr({c}, ?) > 0", (v,)).fetchone()[0] for t, c in C for k, v in F.items()}
b = counts(); print("before", {k: v for k, v in b.items() if v})
n0 = con.total_changes
con.execute("BEGIN IMMEDIATE")
for t, c in [("items", "local_path"), ("items", "repo_path"), ("blobs", "repo_path")]:
    con.execute(f"UPDATE {t} SET {c} = replace({c}, ?, ?) WHERE instr({c}, ?) > 0",
                ("C:\\KAS-Corpus\\learning\\", "C:\\KAS-Corpus\\Smart-Leiloes\\", "C:\\KAS-Corpus\\learning\\"))
con.execute("UPDATE items SET extra = replace(extra, ?, ?) WHERE instr(extra, ?) > 0",
            ("C:\\\\KAS-Corpus\\\\learning\\\\", "C:\\\\KAS-Corpus\\\\Smart-Leiloes\\\\", "C:\\\\KAS-Corpus\\\\learning\\\\"))
con.execute("COMMIT")
a = counts(); rows = con.total_changes - n0
ok_int = con.execute("PRAGMA integrity_check").fetchone()[0]
paths = [p for (p,) in con.execute("SELECT local_path FROM items WHERE local_path IS NOT NULL ORDER BY random() LIMIT 100")]
exist = sum(os.path.exists(p) for p in paths)
print(f"rows rewritten {rows}; left {sum(a.values())}; integrity {ok_int}; sampled {len(paths)} local_path, exist {exist}")
con.close()
sys.exit(0 if sum(a.values()) == 0 and ok_int == "ok" and rows == sum(b.values()) and (dry or exist == len(paths)) else 1)
'@
if ($Dry) { $rc = Invoke-Py $mg08 @($db, (Join-Path $DryDir "kas.db"), "1") }
else { $rc = Invoke-Py $mg08 @($db, (Join-Path (Split-Path $db) "kas.db.pre-rename"), "0") }
Assert-Check ($rc -eq 0) "MG-08" "$(if ($Dry) { 'on the dry-run copy' } else { 'live kas.db, backup kas.db.pre-rename' })"

# MG-09 code paths
Push-Location $Repo
if (-not $Dry) { git apply $Patch; $rc = $LASTEXITCODE } else { git apply --check $Patch; $rc = $LASTEXITCODE }
Assert-Check ($rc -eq 0) "MG-09-patch" $Patch
$allowed = 'NOTE5_CORPUS|kas-switchover-note5\.ps1|Note5Root|test_store_dcs4\.py|^PLAN\.md'
$hits = @(git grep -n -i -E 'KAS-Corpus[\\/]+learning' -- kas tests '*.ps1' CLAUDE.md '.claude/*.json' PLAN.md ':!**/__pycache__/**' ':!kas-rename.ps1' | Where-Object { $_ -notmatch $allowed })
Pop-Location
if (-not $Dry) {
    Assert-Check ($hits.Count -eq 0) "MG-09-grep" "$($hits.Count) hit(s) outside the Note5/PLAN.md allow-list $($hits -join ' | ')"
    $testsAfter = Get-PytestCount
    Assert-Check ($testsAfter -eq $testsBefore) "MG-09-pytest" "$testsAfter passed (before $testsBefore)"
    $statusAfter = Get-QueueStatus $New
    Assert-Check ($statusAfter -eq $statusBefore) "MG-09-status" "gpu_queue --status identical"
    $env:KAS_CORPUS = $New; & $Py (Join-Path $Repo "kas\check_corpus.py") counts --strict 2>&1 | ForEach-Object { Write-Step "  $_" }; $rc = $LASTEXITCODE; Remove-Item Env:KAS_CORPUS
    Assert-Check ($rc -eq 0) "MG-09-check_corpus" "counts --strict exit $rc"
} else {
    Write-Step "WHATIF MG-09 grep (before the patch): $($hits.Count) hit(s) the patch must clear: $($hits -join ' | ')"
}
Write-Step "DONE $(if ($Dry) { 'WHATIF' } else { 'MG-07..09 PASS; next: PLAN.md via doc-versions, restart browsers on the new path' })"
