# Merge the corpus back onto C: (user, 2026-12-10, choice "c"): videos D: -> C:, junction removed,
# SmartApp D: -> C:. The D: source is deleted only after 282/282 SHA-256 match store-verify.csv.
# Run detached: Start-Process pwsh -ArgumentList '-File', '<this script>' -WindowStyle Hidden
$ErrorActionPreference = 'Stop'
$src  = 'D:\KAS-Corpus\ROI-Investimentos\Smart-Leiloes\media\videos'
$dst  = 'C:\KAS-Corpus\Smart-Leiloes\media\videos'
$tmp  = "$dst.new"
$csv  = 'C:\KAS-Corpus\Smart-Leiloes\store-verify.csv'
$log  = 'C:\KAS-Corpus\logs\videos-to-c.log'
function Write-Log($m) { "$(Get-Date -Format s) $m" | Add-Content $log }

Write-Log 'start: robocopy D: -> C: (.new)'
robocopy $src $tmp *.mp4 /E /COPY:DAT /R:2 /W:5 /NP /NFL /NDL /LOG+:"C:\KAS-Corpus\logs\videos-to-c-robocopy.log" | Out-Null
if ($LASTEXITCODE -ge 8) { Write-Log "FAIL robocopy exit $LASTEXITCODE"; exit 1 }

$want = Import-Csv $csv
$bad = 0; $n = 0
foreach ($r in $want) {
  $f = Join-Path $tmp $r.name
  if (-not (Test-Path $f)) { Write-Log "MISSING $($r.name)"; $bad++; continue }
  $h = (Get-FileHash $f -Algorithm SHA256).Hash.ToLower()
  if ($h -ne $r.sha_dcs4.ToLower() -or (Get-Item $f).Length -ne [int64]$r.size_dcs4) { Write-Log "MISMATCH $($r.name)"; $bad++ } else { $n++ }
}
Write-Log "verify: $n of $($want.Count) match, $bad bad"
if ($bad -gt 0 -or $n -ne 282) { Write-Log 'FAIL verify; junction and D: left untouched'; exit 1 }

# Swap: remove the junction only (rmdir on a junction never touches its target), then rename.
$j = Get-Item $dst -Force
if ($j.LinkType -ne 'Junction') { Write-Log 'FAIL videos is not a junction'; exit 1 }
cmd /c rmdir "$dst"
Rename-Item $tmp 'videos'
Write-Log 'swap done: C: videos is a real folder'

Remove-Item 'D:\KAS-Corpus\ROI-Investimentos\Smart-Leiloes' -Recurse -Force
Write-Log 'D: Smart-Leiloes videos deleted'

if (-not (Test-Path 'C:\KAS-Corpus\SmartApp')) {
  robocopy 'D:\KAS-Corpus\ROI-Investimentos\SmartApp' 'C:\KAS-Corpus\SmartApp' /E /MOVE /COPY:DAT /R:2 /W:5 /NP /NFL /NDL /LOG+:"C:\KAS-Corpus\logs\videos-to-c-robocopy.log" | Out-Null
  Write-Log "SmartApp moved to C: (robocopy exit $LASTEXITCODE)"
} else { Write-Log 'SKIP SmartApp: C:\KAS-Corpus\SmartApp exists' }
Write-Log 'DONE'
