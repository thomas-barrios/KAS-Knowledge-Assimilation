# Registers the "KAS-Sync" scheduled task for the current user (adapted from WAS).
# Every hour + at logon. Runs only while the user is logged on (no stored password).
# -OffsetMinutes staggers machines and avoids WAS-Claude-Sync (:05 note5, :35 dcs4). Default :20.
param([int]$OffsetMinutes = 20)
$script = Join-Path $PSScriptRoot 'kas-sync.ps1'
$action = New-ScheduledTaskAction -Execute 'powershell.exe' -Argument "-NoProfile -NonInteractive -WindowStyle Hidden -ExecutionPolicy Bypass -File `"$script`""
$t1 = New-ScheduledTaskTrigger -Once -At (Get-Date).Date.AddMinutes($OffsetMinutes) -RepetitionInterval (New-TimeSpan -Hours 1)
$t2 = New-ScheduledTaskTrigger -AtLogOn -User "$env:USERDOMAIN\$env:USERNAME"
$principal = New-ScheduledTaskPrincipal -UserId "$env:USERDOMAIN\$env:USERNAME" -LogonType Interactive -RunLevel Limited
$settings = New-ScheduledTaskSettingsSet -StartWhenAvailable -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries -ExecutionTimeLimit (New-TimeSpan -Minutes 5) -MultipleInstances IgnoreNew
Register-ScheduledTask -TaskName 'KAS-Sync' -Action $action -Trigger $t1,$t2 -Principal $principal -Settings $settings -Description "Sync $PSScriptRoot with github.com/thomas-barrios/KAS-Knowledge-Assimilation" -Force | Out-Null
Get-ScheduledTask -TaskName 'KAS-Sync' | Select-Object TaskName, State
