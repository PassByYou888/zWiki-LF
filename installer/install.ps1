# zWiki-LF post-extraction installer (per-user, no admin required).
# Called by install.cmd from the 7-Zip SFX installer, or run manually from the
# portable folder.  Creates Start Menu / Desktop shortcuts with distinct icons,
# registers an uninstall entry, then launches the control center (--first-run)
# which downloads the local model and starts all services.
param(
    [string]$InstallDir = '',
    [switch]$NoLaunch,
    [switch]$NoDesktop,
    [switch]$NoShortcuts
)
$ErrorActionPreference = 'Stop'
$scriptRoot = $PSScriptRoot
$payloadDir = Join-Path $scriptRoot 'payload'
$isBundle = Test-Path -LiteralPath $payloadDir
if (-not $InstallDir) {
    if ($isBundle) {
        $InstallDir = Join-Path $env:LOCALAPPDATA 'Programs\zWiki-LF'
    } else {
        $InstallDir = $scriptRoot
    }
}
$oldExe = Join-Path $InstallDir 'zWiki 控制中心.exe'
$installAbs = [System.IO.Path]::GetFullPath($InstallDir)
if (Test-Path -LiteralPath $oldExe) {
    try { & $oldExe --headless --stop --install-root $InstallDir 2>$null | Out-Null } catch { }
    # Upgrade: close an already-open control center window from this install so
    # its EXE files are not locked while Copy-Item replaces them.
    try {
        Get-CimInstance Win32_Process -Filter "Name='zWiki 控制中心.exe'" -ErrorAction SilentlyContinue | ForEach-Object {
            $pExe = $_.ExecutablePath
            if ($pExe -and ([System.IO.Path]::GetFullPath($pExe)).StartsWith($installAbs, [System.StringComparison]::OrdinalIgnoreCase)) {
                Stop-Process -Id $_.ProcessId -Force -ErrorAction SilentlyContinue
            }
        }
        Start-Sleep -Milliseconds 900
    } catch { }
}
if ($isBundle) {
    New-Item -ItemType Directory -Force -Path $InstallDir | Out-Null
    Copy-Item -Path (Join-Path $payloadDir '*') -Destination $InstallDir -Recurse -Force
    Write-Host "已复制程序文件到 $InstallDir"
}
$InstallDir = (Resolve-Path -LiteralPath $InstallDir).Path
$exe = Join-Path $InstallDir 'zWiki 控制中心.exe'
$icons = Join-Path $InstallDir 'assets\icons'
$version = '0.6.0'
try {
    $verFile = Join-Path $InstallDir 'VERSION'
    if (Test-Path -LiteralPath $verFile) { $version = (Get-Content -LiteralPath $verFile -Raw).Trim() }
} catch { }

Write-Host "zWiki-LF $version 安装：$InstallDir"

if (-not (Test-Path -LiteralPath $exe)) {
    throw "安装不完整：找不到 $exe"
}

# Upgrade: stop any service from an older installed copy before touching files.
try {
    & $exe --headless --stop --install-root $InstallDir 2>$null | Out-Null
} catch { }

function New-ZWikiShortcut {
    param(
        [string]$Path,
        [string]$TargetPath,
        [string]$Arguments = '',
        [string]$WorkingDirectory = '',
        [string]$IconPath = '',
        [string]$Description = ''
    )
    $shell = New-Object -ComObject WScript.Shell
    $lnk = $shell.CreateShortcut($Path)
    $lnk.TargetPath = $TargetPath
    if ($Arguments) { $lnk.Arguments = $Arguments }
    if ($WorkingDirectory) { $lnk.WorkingDirectory = $WorkingDirectory }
    if ($IconPath) { $lnk.IconLocation = "$IconPath,0" }
    if ($Description) { $lnk.Description = $Description }
    $lnk.Save()
}

if (-not $NoShortcuts) {
    $startDir = Join-Path $env:APPDATA 'Microsoft\Windows\Start Menu\Programs\zWiki-LF'
    New-Item -ItemType Directory -Force -Path $startDir | Out-Null
    $defs = @(
        @{ Name = 'zWiki-LF 控制中心'; Args = ''; Icon = 'zwiki_control.ico'; Desc = '一键启动 Wiki 服务器、模型、Z-AgentHub 与桌面工具' },
        @{ Name = 'zWiki Studio 编辑器'; Args = '--open-tool studio'; Icon = 'zwiki_studio.ico'; Desc = '桌面内置编辑器（LingoFuse / LCL）' },
        @{ Name = 'zWiki 提交台'; Args = '--open-tool submitter'; Icon = 'zwiki_submitter.ico'; Desc = '外部工具流提交表单' },
        @{ Name = 'zWiki 审核台'; Args = '--open-tool review'; Icon = 'zwiki_review.ico'; Desc = '审核队列工作台' },
        @{ Name = '打开 zWiki 网页版'; Args = '--open-web'; Icon = 'zwiki_web.ico'; Desc = '桌面与手机浏览器编辑工具' }
    )
    foreach ($d in $defs) {
        $ink = Join-Path $icons $d.Icon
        $lnkArgs = $d.Args
        if ($lnkArgs) { $lnkArgs = '--install-root "' + $InstallDir + '" ' + $lnkArgs }
        New-ZWikiShortcut -Path (Join-Path $startDir ($d.Name + '.lnk')) -TargetPath $exe `
            -Arguments $lnkArgs -WorkingDirectory $InstallDir -IconPath $ink -Description $d.Desc
    }
    # Uninstall shortcut uses the installer icon and a fixed PowerShell command.
    $uninstallPs1 = Join-Path $InstallDir 'uninstall.ps1'
    if (Test-Path -LiteralPath $uninstallPs1) {
        New-ZWikiShortcut -Path (Join-Path $startDir '卸载 zWiki-LF.lnk') `
            -TargetPath 'powershell.exe' `
            -Arguments ('-NoProfile -ExecutionPolicy Bypass -File "' + $uninstallPs1 + '" -InstallDir "' + $InstallDir + '"') `
            -WorkingDirectory $InstallDir -IconPath (Join-Path $icons 'zwiki_installer.ico') `
            -Description '卸载 zWiki-LF（可选择保留用户数据）'
    }
    if (-not $NoDesktop) {
        $desktop = [Environment]::GetFolderPath('Desktop')
        if ($desktop -and (Test-Path -LiteralPath $desktop)) {
            foreach ($d in @($defs[0], $defs[1], $defs[4])) {
                $lnkArgs = $d.Args
                if ($lnkArgs) { $lnkArgs = '--install-root "' + $InstallDir + '" ' + $lnkArgs }
                New-ZWikiShortcut -Path (Join-Path $desktop ($d.Name + '.lnk')) -TargetPath $exe `
                    -Arguments $lnkArgs -WorkingDirectory $InstallDir -IconPath (Join-Path $icons $d.Icon) -Description $d.Desc
            }
        }
    }
    Write-Host '已创建开始菜单与桌面快捷方式（均带独立图标）'
}

# Per-user uninstall entry in Settings > Apps.
try {
    $regPath = 'HKCU:\Software\Microsoft\Windows\CurrentVersion\Uninstall\zWiki-LF'
    New-Item -Path $regPath -Force | Out-Null
    $sizeKb = 0
    try {
        $sizeKb = [int]((Get-ChildItem -LiteralPath $InstallDir -Recurse -File -ErrorAction SilentlyContinue |
            Measure-Object Length -Sum).Sum / 1KB)
    } catch { }
    $uninstallPs1 = Join-Path $InstallDir 'uninstall.ps1'
    New-ItemProperty -Path $regPath -Name DisplayName -Value "zWiki-LF Wiki 信息系统 $version" -PropertyType String -Force | Out-Null
    New-ItemProperty -Path $regPath -Name DisplayVersion -Value $version -PropertyType String -Force | Out-Null
    New-ItemProperty -Path $regPath -Name Publisher -Value 'Z 系 / PassByYou888' -PropertyType String -Force | Out-Null
    New-ItemProperty -Path $regPath -Name InstallLocation -Value $InstallDir -PropertyType String -Force | Out-Null
    New-ItemProperty -Path $regPath -Name DisplayIcon -Value (Join-Path $icons 'zwiki_control.ico') -PropertyType String -Force | Out-Null
    New-ItemProperty -Path $regPath -Name UninstallString -Value ('powershell.exe -NoProfile -ExecutionPolicy Bypass -File "' + $uninstallPs1 + '" -InstallDir "' + $InstallDir + '"') -PropertyType String -Force | Out-Null
    New-ItemProperty -Path $regPath -Name NoModify -Value 1 -PropertyType DWord -Force | Out-Null
    New-ItemProperty -Path $regPath -Name NoRepair -Value 1 -PropertyType DWord -Force | Out-Null
    if ($sizeKb -gt 0) {
        New-ItemProperty -Path $regPath -Name EstimatedSize -Value $sizeKb -PropertyType DWord -Force | Out-Null
    }
} catch {
    Write-Host "注册卸载项失败（不影响使用）：$($_.Exception.Message)"
}

Write-Host '安装完成。首次运行将下载本地模型（Qwen3-0.6B，约 610 MB），随后自动启动全部服务。'

if (-not $NoLaunch) {
    Start-Process -FilePath $exe -ArgumentList @('--install-root', $InstallDir, '--first-run') -WorkingDirectory $InstallDir
} else {
    Write-Host '已按 -NoLaunch 跳过自动启动，可运行 zWiki 控制中心.exe --first-run 手动开始。'
}