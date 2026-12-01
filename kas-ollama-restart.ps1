# One-time Ollama restart with OLLAMA_NUM_PARALLEL=1 (CLAUDE.md v05, brief v02). Rolls back to 4 on failure.
param([int]$Parallel = 1)
$ErrorActionPreference = 'Stop'
$exe = 'C:\Users\Wolf\AppData\Local\Programs\Ollama\ollama.exe'
$log = 'C:\KAS-Corpus\logs\gpu-ollama-serve.log'  # outside the corpus folder, so renaming it never meets an open handle
function Up { try { (Invoke-RestMethod http://127.0.0.1:11434/api/version -TimeoutSec 3).version } catch { $null } }
function Stop-Ollama {
    Get-CimInstance Win32_Process -Filter "Name='ollama.exe' or Name='llama-server.exe'" |
        ForEach-Object { Stop-Process -Id $_.ProcessId -Force -ErrorAction SilentlyContinue }
    for ($i = 0; $i -lt 30 -and (Up); $i++) { Start-Sleep 1 }
}
function Start-Ollama([string]$n) {
    [Environment]::SetEnvironmentVariable('OLLAMA_NUM_PARALLEL', $n, 'User')
    $env:OLLAMA_NUM_PARALLEL = $n
    $env:OLLAMA_FLASH_ATTENTION = '1'; $env:OLLAMA_KV_CACHE_TYPE = 'q8_0'; $env:OLLAMA_KEEP_ALIVE = '-1'
    $p = Start-Process $exe -ArgumentList 'serve' -WindowStyle Hidden -RedirectStandardOutput "$log.out" -RedirectStandardError $log -PassThru
    for ($i = 0; $i -lt 60 -and -not (Up); $i++) { Start-Sleep 1 }
    return $p
}
"before: $(Get-Date -Format HH:mm:ss) version=$(Up) user NUM_PARALLEL=$([Environment]::GetEnvironmentVariable('OLLAMA_NUM_PARALLEL','User'))"
Stop-Ollama
"stopped: up=$([bool](Up))"
$p = Start-Ollama "$Parallel"
$v = Up
if (-not $v) {
    "FAILED to come up with NUM_PARALLEL=${Parallel}: rolling back to 4"
    Stop-Ollama
    $p = Start-Ollama '4'
    "rollback: pid=$($p.Id) version=$(Up)"
    exit 1
}
"started: $(Get-Date -Format HH:mm:ss) pid=$($p.Id) version=$v user NUM_PARALLEL=$([Environment]::GetEnvironmentVariable('OLLAMA_NUM_PARALLEL','User'))"
Select-String -Path $log -Pattern 'OLLAMA_NUM_PARALLEL:\d+|OLLAMA_FLASH_ATTENTION:\w+|OLLAMA_KV_CACHE_TYPE:\w+' -AllMatches |
    Select-Object -Last 1 | ForEach-Object { $_.Matches.Value -join ' ' }
