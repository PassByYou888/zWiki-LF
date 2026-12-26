# zWiki-LF uninstaller (per-user, no admin required).
# Stops the bundled services, removes shortcuts / uninstall registry entry and
# the install directory.  User data (wiki DB, logs, downloaded model, tokens)
# lives in %LOCALAPPDATA%\zWiki-LF and is kept by default; pass -PurgeUserData
# to delete it too.
param(
    [string]$InstallDir = '',
    [switch]$PurgeUserData,
    [switch]$Silent
)
$ErrorActionPreference = 'Continue'
if (-not $InstallDir) { $InstallDir = $PSScriptRoot }
if (Test-Path -LiteralPath $InstallDir) {
    $InstallDir = (Resolve-Path -LiteralPath $InstallDir).Path
}
$userDir = Join-Path $env:LOCALAPPDATA 'zWiki-LF'

if (-not $Silent -and -not $PurgeUserData) {
    Write-Host "zWiki-LF 卸载程序"
    Write-Host "安装目录：$InstallDir"
    Write-Host "用户数据：$userDir（Wiki 数据库、日志、已下载模型、令牌）"
    $ans = Read-Host '是否同时删除用户数据？输入 y 删除，直接回车保留 [保留]'
    if ($ans -match '^(y|yes)$') { $PurgeUserData = $true }
    $confirm = Read-Host '确认卸载 zWiki-LF？输入 y 继续 [y]'
    if ($confirm -and $confirm -notmatch '^(y|yes)$') { Write-Host '已取消。'; exit 0 }
}

$exe = Join-Path $InstallDir 'zWiki 控制中心.exe'
if (Test-Path -LiteralPath $exe) {
    try { & $exe --headless --stop --install-root $InstallDir 2>$null | Out-Null } catch { }
}
# Close any open control center window from this install so its EXE files are
# released before the install directory is removed.
try {
    $installAbs = [System.IO.Path]::GetFullPath($InstallDir)
    Get-CimInstance Win32_Process -Filter "Name='zWiki 控制中心.exe'" -ErrorAction SilentlyContinue | ForEach-Object {
        $pExe = $_.ExecutablePath
        if ($pExe -and ([System.IO.Path]::GetFullPath($pExe)).StartsWith($installAbs, [System.StringComparison]::OrdinalIgnoreCase)) {
            Stop-Process -Id $_.ProcessId -Force -ErrorAction SilentlyContinue
        }
    }
    Start-Sleep -Milliseconds 800
} catch { }
# Fallback: stop any leftover bundled runtime by pid files.
$runDir = Join-Path $userDir 'run'
if (Test-Path -LiteralPath $runDir) {
    Get-ChildItem -LiteralPath $runDir -Filter '*.pid' -ErrorAction SilentlyContinue | ForEach-Object {
        try {
            $pidValue = [int]((Get-Content -LiteralPath $_.FullName -Raw).Trim().Split(' ')[0])
            if ($pidValue -gt 0) { & taskkill /PID $pidValue /T /F 2>$null | Out-Null }
        } catch { }
    }
}

$startDir = Join-Path $env:APPDATA 'Microsoft\Windows\Start Menu\Programs\zWiki-LF'
if (Test-Path -LiteralPath $startDir) {
    Remove-Item -LiteralPath $startDir -Recurse -Force -ErrorAction SilentlyContinue
}
$desktop = [Environment]::GetFolderPath('Desktop')
if ($desktop -and (Test-Path -LiteralPath $desktop)) {
    foreach ($name in @('zWiki-LF 控制中心.lnk', 'zWiki Studio 编辑器.lnk', '打开 zWiki 网页版.lnk')) {
        $lnk = Join-Path $desktop $name
        if (Test-Path -LiteralPath $lnk) { Remove-Item -LiteralPath $lnk -Force -ErrorAction SilentlyContinue }
    }
}
Remove-Item -Path 'HKCU:\Software\Microsoft\Windows\CurrentVersion\Uninstall\zWiki-LF' -Recurse -Force -ErrorAction SilentlyContinue

if ($PurgeUserData -and (Test-Path -LiteralPath $userDir)) {
    Remove-Item -LiteralPath $userDir -Recurse -Force -ErrorAction SilentlyContinue
    Write-Host "已删除用户数据：$userDir"
} elseif (Test-Path -LiteralPath $userDir) {
    Write-Host "已保留用户数据：$userDir"
}

if (Test-Path -LiteralPath $InstallDir) {
    Set-Location -LiteralPath $env:TEMP
    Remove-Item -LiteralPath $InstallDir -Recurse -Force -ErrorAction SilentlyContinue
    if (Test-Path -LiteralPath $InstallDir) {
        Start-Sleep -Milliseconds 600
        Remove-Item -LiteralPath $InstallDir -Recurse -Force -ErrorAction SilentlyContinue
    }
}
Write-Host 'zWiki-LF 已卸载。'
if (-not $Silent) { Start-Sleep -Seconds 1 }