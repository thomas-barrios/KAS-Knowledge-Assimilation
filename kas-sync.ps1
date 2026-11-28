# KAS sync (adapted from WAS-Wolf-AI-Setup/was-sync.ps1).
# Works on the folder this script lives in. Order: commit local -> pull --rebase -> push.
# On conflict: abort, log, exit 1 (resolve by hand). Guard: never commits secrets or files > 10 MB.
$root = $PSScriptRoot
$log  = Join-Path $root 'kas-sync.log'
function W($m) { "$(Get-Date -Format s) [$env:COMPUTERNAME] $m" | Out-File $log -Append -Encoding utf8 }
Set-Location $root

if ((Test-Path .git\rebase-merge) -or (Test-Path .git\rebase-apply)) { W 'rebase pendiente de una corrida anterior: resolver a mano'; exit 1 }

git add -A 2>&1 | Out-Null

# Guard: unstage everything and stop if a staged file looks like a secret or is too big.
$staged = @(git diff --cached --name-only)
$bad = @()
foreach ($f in $staged) {
    if (($f -match '(?i)(token|secret|cookie|credential)' -and $f -notmatch '(?i)\.(py|ps1|md|toml|ya?ml)$') -or $f -match '(?i)(^|/)\.env($|\.)|\.(pem|key|token)$') { $bad += "secreto? $f" }
    elseif ((Test-Path $f) -and ((Get-Item $f).Length -gt 10MB)) { $bad += "grande $f" }
}
if ($bad.Count -gt 0) {
    git reset -q 2>&1 | Out-Null
    W ("BLOQUEADO, nada commiteado: " + ($bad -join '; ') + ' -> agregar a .gitignore')
    exit 1
}

git diff --cached --quiet
if ($LASTEXITCODE -ne 0) {
    git commit -q -m "wip: auto-sync $env:COMPUTERNAME $(Get-Date -Format s)" 2>&1 | ForEach-Object { W $_ }
}

git pull --rebase -q 2>&1 | ForEach-Object { W $_ }
if ($LASTEXITCODE -ne 0) {
    git rebase --abort 2>&1 | Out-Null
    W 'CONFLICTO en pull --rebase: nada se sobrescribio; resolver a mano'
    exit 1
}

git push -q 2>&1 | ForEach-Object { W $_ }
if ($LASTEXITCODE -ne 0) { W 'push fallo'; exit 1 }
W 'ok'

$lines = Get-Content $log -ErrorAction SilentlyContinue
if ($lines.Count -gt 500) { $lines | Select-Object -Last 300 | Set-Content $log -Encoding utf8 }
