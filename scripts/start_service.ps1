# Start the zWiki-LF service (LingoFuse App "Wiki" on ipc:wiki + local web UI on 127.0.0.1:8790).
#
#   powershell -ExecutionPolicy Bypass -File scripts\start_service.ps1
#   powershell -ExecutionPolicy Bypass -File scripts\start_service.ps1 -WebOnly -Port 8791
#   powershell -ExecutionPolicy Bypass -File scripts\start_service.ps1 -Foreground
#
# Python: $env:ZWIKI_LF_PYTHON, or python.exe / py.exe on PATH.
param(
    [int]$Port = 0,
    [switch]$WebOnly,
    [switch]$Foreground
)
$ErrorActionPreference = 'Stop'
$repo = Split-Path -Parent (Split-Path -Parent $MyInvocation.MyCommand.Path)
$py = $env:ZWIKI_LF_PYTHON
if (-not $py) {
    $c = Get-Command python.exe -ErrorAction SilentlyContinue
    if ($c) { $py = $c.Source }
}
if (-not $py) { throw 'python.exe not found; set ZWIKI_LF_PYTHON to a Python 3.11+ interpreter.' }

$logDir = Join-Path $repo 'logs'
New-Item -ItemType Directory -Force -Path $logDir | Out-Null
$entry = Join-Path $repo 'wiki_lf_service.py'
$pyArgs = @('-X', 'utf8', $entry)
if ($WebOnly) { $pyArgs += '--web-only' }
if ($Port -gt 0) { $pyArgs += @('--port', "$Port") }

if ($Foreground) {
    Set-Location $repo
    & $py @pyArgs
    exit $LASTEXITCODE
}

$outLog = Join-Path $logDir 'service_out.log'
$errLog = Join-Path $logDir 'service_err.log'
$p = Start-Process -FilePath $py -ArgumentList $pyArgs -WorkingDirectory $repo -WindowStyle Hidden `
    -RedirectStandardOutput $outLog -RedirectStandardError $errLog -PassThru
$pidFile = Join-Path $logDir 'service.pid'
Set-Content -LiteralPath $pidFile -Value $p.Id -Encoding ASCII
Write-Host "zWiki-LF service started, pid=$($p.Id), logs: $logDir"
$web = if ($Port -gt 0) { $Port } else { 8790 }
for ($i = 0; $i -lt 30; $i++) {
    Start-Sleep -Milliseconds 500
    try {
        $r = Invoke-WebRequest ("http://127.0.0.1:%d/api/health" -f $web) -UseBasicParsing -TimeoutSec 2
        if ($r.StatusCode -eq 200) { Write-Host "health: $($r.Content)"; exit 0 }
    } catch { }
    if ($p.HasExited) { Write-Host "service exited early, code=$($p.ExitCode); see $errLog"; exit 1 }
}
Write-Host "service did not answer on port $web within 15s; see $outLog / $errLog"
exit 1