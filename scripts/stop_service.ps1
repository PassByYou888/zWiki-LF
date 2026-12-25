# Stop a zWiki-LF service started by scripts\start_service.ps1.
#
#   powershell -ExecutionPolicy Bypass -File scripts\stop_service.ps1
#   powershell -ExecutionPolicy Bypass -File scripts\stop_service.ps1 -Port 8790
param(
    [int]$Port = 8790
)
$ErrorActionPreference = 'Continue'
$repo = Split-Path -Parent (Split-Path -Parent $MyInvocation.MyCommand.Path)
$pidFile = Join-Path $repo 'logs\service.pid'
$stopped = $false
if (Test-Path -LiteralPath $pidFile) {
    $procId = (Get-Content -LiteralPath $pidFile -ErrorAction SilentlyContinue | Select-Object -First 1)
    if ($procId -and ($procId.Trim() -match '^\d+$')) {
        $proc = Get-Process -Id ([int]$procId.Trim()) -ErrorAction SilentlyContinue
        if ($proc) {
            Stop-Process -Id $proc.Id -Force -ErrorAction SilentlyContinue
            Write-Host "stopped pid $($proc.Id)"
            $stopped = $true
        }
    }
    Remove-Item -LiteralPath $pidFile -Force -ErrorAction SilentlyContinue
}
if (-not $stopped) {
    Write-Host 'no running service pid recorded; trying HTTP shutdown'
    try {
        Invoke-WebRequest ("http://127.0.0.1:%d/api/health" -f $Port) -UseBasicParsing -TimeoutSec 2 | Out-Null
        Write-Host 'service still answers health; stop it with the LingoFuse wiki.shutdown API or Task Manager'
    } catch {
        Write-Host 'service is not running'
    }
}