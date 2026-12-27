# Build the zWiki-LF Windows installer + portable bundle.
#
#   powershell -ExecutionPolicy Bypass -File installer\build_installer.ps1
#
# Prerequisites on the build machine (pass paths via parameters or ZWIKI_* env vars):
#   * Python with PyInstaller 6.x (SystemPython / ZWIKI_SYSTEM_PYTHON)
#   * Lazarus / FPC + windres (LazBuild / ZWIKI_LAZBUILD, optional WinRes / ZWIKI_WINRES)
#   * Z core units (ZCoreDir / ZWIKI_ZCORE_DIR), repo deploy DLLs and LingoFuse package
#   * sibling repos or parameters: Z-AgentChat runtime (py312 + llama.cpp),
#     Z-AgentHub source (bundled MCP hub) and a local `lingofuse` package.
#   * a 7zS SFX stub EXE (SfxStubSource / ZWIKI_SFX_STUB_SOURCE) or cached installer\tools\7zS.sfx
# All assets/outputs stay out of Git (installer\stage, installer\build, dist).
param(
    [string]$OutputDir = '',
    [string]$PythonRuntime = '',
    [string]$LlamaRuntime = '',
    [string]$ZAgentHubDir = '',
    [string]$ZCoreDir = '',
    [string]$LingoFusePython = '',
    [string]$SystemPython = '',
    [string]$LazBuild = '',
    [string]$WinRes = '',
    [string]$SevenZip = '',
    [string]$SfxStubSource = '',
    [string]$LingoFuseLicense = '',
    [string]$MarkItDownDir = '',
    [int]$Compression = 5,
    [switch]$RegenerateIcons,
    [switch]$SkipPascal,
    [switch]$SkipPip
)
$ErrorActionPreference = 'Stop'
$repo = Split-Path -Parent $PSScriptRoot
$version = '0.10.0'
if (-not $OutputDir) { $OutputDir = Join-Path $repo 'dist' }
New-Item -ItemType Directory -Force -Path $OutputDir | Out-Null

# Resolve optional inputs from environment variables, PATH or sibling repos so the
# script contains no machine-specific paths.
function Get-EnvOrEmpty([string]$Name) {
    $v = [Environment]::GetEnvironmentVariable($Name)
    if ($v) { return $v }
    return ''
}
if (-not $PythonRuntime) { $PythonRuntime = Get-EnvOrEmpty 'ZWIKI_PYTHON_RUNTIME' }
if (-not $LlamaRuntime) { $LlamaRuntime = Get-EnvOrEmpty 'ZWIKI_LLAMA_RUNTIME' }
if (-not $ZAgentHubDir) { $ZAgentHubDir = Get-EnvOrEmpty 'ZWIKI_AGENTHUB_DIR' }
if (-not $ZCoreDir) { $ZCoreDir = Get-EnvOrEmpty 'ZWIKI_ZCORE_DIR' }
if (-not $LingoFusePython) { $LingoFusePython = Get-EnvOrEmpty 'ZWIKI_LINGOFUSE_PYTHON' }
if ($LingoFusePython -and (Test-Path -LiteralPath (Join-Path $LingoFusePython 'Lib\site-packages\lingofuse'))) { $LingoFusePython = Join-Path $LingoFusePython 'Lib\site-packages\lingofuse' }
if (-not $SystemPython) { $SystemPython = Get-EnvOrEmpty 'ZWIKI_SYSTEM_PYTHON' }
if (-not $LazBuild) { $LazBuild = Get-EnvOrEmpty 'ZWIKI_LAZBUILD' }
if (-not $WinRes) { $WinRes = Get-EnvOrEmpty 'ZWIKI_WINRES' }
if (-not $SevenZip) { $SevenZip = Get-EnvOrEmpty 'ZWIKI_SEVENZIP' }
if (-not $SfxStubSource) { $SfxStubSource = Get-EnvOrEmpty 'ZWIKI_SFX_STUB_SOURCE' }
if (-not $LingoFuseLicense) { $LingoFuseLicense = Get-EnvOrEmpty 'ZWIKI_LINGOFUSE_LICENSE' }

$repoParent = Split-Path -Parent $repo
if (-not $SystemPython) {
    $cmd = Get-Command python -ErrorAction SilentlyContinue
    if ($cmd) { $SystemPython = $cmd.Source }
}
if (-not $LazBuild) {
    $cmd = Get-Command lazbuild -ErrorAction SilentlyContinue
    if ($cmd) { $LazBuild = $cmd.Source }
}
if (-not $WinRes -and $LazBuild) {
    $candidate = Join-Path (Split-Path -Parent $LazBuild) 'fpc\3.2.2\bin\x86_64-win64\windres.exe'
    if (Test-Path -LiteralPath $candidate) { $WinRes = $candidate }
}
if (-not $SevenZip) {
    $cmd = Get-Command 7z -ErrorAction SilentlyContinue
    if ($cmd) { $SevenZip = $cmd.Source }
}
if (-not $SevenZip -and $env:ProgramFiles) {
    $candidate = Join-Path $env:ProgramFiles '7-Zip\7z.exe'
    if (Test-Path -LiteralPath $candidate) { $SevenZip = $candidate }
}
if (-not $ZAgentHubDir) {
    $candidate = Join-Path $repoParent 'Z-AgentHub'
    if (Test-Path -LiteralPath (Join-Path $candidate 'src')) { $ZAgentHubDir = $candidate }
}
if (-not $ZCoreDir) {
    $candidate = Join-Path $repoParent 'zCore\src'
    if (Test-Path -LiteralPath $candidate) { $ZCoreDir = $candidate }
}
if (-not $PythonRuntime) {
    $candidate = Join-Path $repoParent 'Z-AgentChat\bin\runtime\python'
    if (Test-Path -LiteralPath $candidate) { $PythonRuntime = $candidate }
}
if (-not $LlamaRuntime) {
    $candidate = Join-Path $repoParent 'Z-AgentChat\bin\runtime\llama'
    if (Test-Path -LiteralPath $candidate) { $LlamaRuntime = $candidate }
}
if (-not $LingoFusePython -and $SystemPython) {
    try {
        $probe = & $SystemPython -c "import os, lingofuse; print(os.path.dirname(os.path.abspath(lingofuse.__file__)))" 2>$null
        $probePath = ($probe | Where-Object { $_ -and (Test-Path -LiteralPath $_.Trim()) } | Select-Object -Last 1)
        if ($LASTEXITCODE -eq 0 -and $probePath) { $LingoFusePython = $probePath.Trim() }
    } catch { }
}
if (-not $LingoFuseLicense) {
    $candidate = Join-Path $repo 'LICENSES\lingofuse-MIT.txt'
    if (Test-Path -LiteralPath $candidate) { $LingoFuseLicense = $candidate }
}

$stage = Join-Path $repo 'installer\stage'
$payload = Join-Path $stage 'payload'
$build = Join-Path $repo 'installer\build'
foreach ($p in @($stage, $build)) {
    if (Test-Path -LiteralPath $p) { Remove-Item -LiteralPath $p -Recurse -Force }
    New-Item -ItemType Directory -Force -Path $p | Out-Null
}
New-Item -ItemType Directory -Force -Path $payload | Out-Null

function Copy-Tree {
    param([string]$Src, [string]$Dst, [string[]]$ExcludeDirs = @('__pycache__'))
    if (-not (Test-Path -LiteralPath $Src)) { throw "源目录不存在：$Src" }
    New-Item -ItemType Directory -Force -Path $Dst | Out-Null
    $args = @($Src, $Dst, '/E', '/NFL', '/NDL', '/NJH', '/NJS', '/NP', '/R:1', '/W:1')
    if ($ExcludeDirs.Count -gt 0) { $args += '/XD'; $args += $ExcludeDirs }
    & robocopy @args | Out-Null
    if ($LASTEXITCODE -ge 8) { throw "robocopy 失败 ($LASTEXITCODE): $Src -> $Dst" }
    $global:LASTEXITCODE = 0
}
function Patch-Icon([string]$Exe, [string]$Icon) {
    & $SystemPython (Join-Path $PSScriptRoot 'patch_icon.py') $Exe $Icon | Out-Null
    if ($LASTEXITCODE -ne 0) { throw "图标写入失败：$Exe" }
}

$missing = @()
if (-not $SystemPython) { $missing += 'SystemPython / ZWIKI_SYSTEM_PYTHON' }
if (-not $PythonRuntime) { $missing += 'PythonRuntime / ZWIKI_PYTHON_RUNTIME' }
if (-not $LlamaRuntime) { $missing += 'LlamaRuntime / ZWIKI_LLAMA_RUNTIME' }
if (-not $LingoFusePython) { $missing += 'LingoFusePython / ZWIKI_LINGOFUSE_PYTHON' }
if (-not $SevenZip) { $missing += 'SevenZip / ZWIKI_SEVENZIP' }
if (-not $ZAgentHubDir) { $missing += 'ZAgentHubDir / ZWIKI_AGENTHUB_DIR' }
if ($missing.Count -gt 0) { throw ("缺少构建参数（请传参数或设置环境变量）：" + ($missing -join ', ')) }
foreach ($req in @($PythonRuntime, $LlamaRuntime, (Join-Path $ZAgentHubDir 'src'), $LingoFusePython, $SevenZip)) {
    if (-not (Test-Path -LiteralPath $req)) { throw "缺少构建依赖：$req" }
}

# ---------------------------------------------------------------- 1. icons
$iconsDir = Join-Path $repo 'installer\icons'
if ($RegenerateIcons -or -not (Test-Path -LiteralPath (Join-Path $iconsDir 'zwiki_control.ico'))) {
    & $SystemPython (Join-Path $iconsDir 'generate_icons.py')
    if ($LASTEXITCODE -ne 0) { throw '图标生成失败' }
}

# ---------------------------------------------------------------- 2. Pascal tools
$binaryDir = Join-Path $repo 'demos\pascal\Binary'
if (-not $SkipPascal) {
    if (-not (Test-Path -LiteralPath $WinRes)) { throw "未找到 windres：$WinRes" }
    if (-not (Test-Path -LiteralPath $ZCoreDir)) { throw "未找到 Z core 目录：$ZCoreDir" }
    $resJobs = @(
        @{ Dir = '_1710_zWiki_Studio'; Ico = 'zwiki_studio.ico' },
        @{ Dir = '_1711_zWiki_Submitter'; Ico = 'zwiki_submitter.ico' },
        @{ Dir = '_1712_zWiki_Review'; Ico = 'zwiki_review.ico' }
    )
    foreach ($job in $resJobs) {
        $proj = Join-Path $repo ("demos\pascal\" + $job.Dir)
        $icoPath = (Join-Path $iconsDir $job.Ico).Replace('\', '/')
        $rcPath = Join-Path $proj 'appicon.rc'
        [System.IO.File]::WriteAllText($rcPath, "MAINICON ICON `"$icoPath`"`r`n",
            (New-Object System.Text.UTF8Encoding($false)))
        & $WinRes -i $rcPath -o (Join-Path $proj 'appicon.res') -O coff
        if ($LASTEXITCODE -ne 0) { throw "windres 失败：$($job.Dir)" }
    }
    if (-not (Test-Path -LiteralPath $binaryDir)) { New-Item -ItemType Directory -Force -Path $binaryDir | Out-Null }
    & powershell.exe -NoProfile -ExecutionPolicy Bypass -File (Join-Path $repo 'demos\pascal\build_demo.ps1') -ZCoreDir $ZCoreDir -LazBuild $LazBuild
    if ($LASTEXITCODE -ne 0) { throw 'Pascal 工具编译失败' }
}
$toolMap = @(
    @{ Src = '_1710_zWiki_Studio.exe'; Dst = 'zWiki Studio.exe'; Ico = 'zwiki_studio.ico' },
    @{ Src = '_1711_zWiki_Submitter.exe'; Dst = 'zWiki 提交台.exe'; Ico = 'zwiki_submitter.ico' },
    @{ Src = '_1712_zWiki_Review.exe'; Dst = 'zWiki 审核台.exe'; Ico = 'zwiki_review.ico' }
)
foreach ($t in $toolMap) {
    $srcExe = Join-Path $binaryDir $t.Src
    if (-not (Test-Path -LiteralPath $srcExe)) { throw "缺少编译产物：$srcExe" }
    $dstExe = Join-Path $payload $t.Dst
    Copy-Item -LiteralPath $srcExe -Destination $dstExe -Force
    Patch-Icon $dstExe (Join-Path $iconsDir $t.Ico)
}
$deployDlls = @('LingoFuse64.dll', 'z_ipc_64.dll', 'mimalloc64.dll', 'mimalloc-redirect.dll')
New-Item -ItemType Directory -Force -Path (Join-Path $payload 'app\deploy') | Out-Null
foreach ($dll in $deployDlls) {
    $src = Join-Path $repo "deploy\$dll"
    if (-not (Test-Path -LiteralPath $src)) { $src = Join-Path $binaryDir $dll }
    if (-not (Test-Path -LiteralPath $src)) { throw "缺少 LingoFuse DLL：$dll" }
    Copy-Item -LiteralPath $src -Destination (Join-Path $payload $dll) -Force
    Copy-Item -LiteralPath $src -Destination (Join-Path $payload "app\deploy\$dll") -Force
}
Write-Host '[1/7] 桌面工具编译与图标完成'

# ---------------------------------------------------------------- 3. app source
$appDst = Join-Path $payload 'app'
New-Item -ItemType Directory -Force -Path $appDst | Out-Null
foreach ($f in @('wiki_lf_service.py', 'wiki_cli.py', 'wiki_mcp.py', 'README.md', 'README_en.md', 'CHANGELOG.md', 'llms.txt', 'LICENSE')) {
    $src = Join-Path $repo $f
    if (Test-Path -LiteralPath $src) { Copy-Item -LiteralPath $src -Destination (Join-Path $appDst $f) -Force }
}
foreach ($d in @('src', 'web', 'config', 'requirements', 'integrations', 'docs')) {
    $src = Join-Path $repo $d
    if (Test-Path -LiteralPath $src) { Copy-Tree $src (Join-Path $appDst $d) }
}
Write-Host '[2/7] Wiki 服务与 Web 资源已入包'

# MarkItDown document conversion engine (Word/PDF/PPT/Excel/HTML -> Markdown).
$mdSrc = $MarkItDownDir
if (-not $mdSrc) {
    $envMd = [Environment]::GetEnvironmentVariable('ZWIKI_MARKITDOWN_DIR')
    if ($envMd) { $mdSrc = $envMd }
}
if (-not $mdSrc) {
    $candMd = Join-Path $repoParent 'Z-AgentHub\installer\cache\markitdown'
    if (Test-Path -LiteralPath (Join-Path $candMd 'markitdown')) { $mdSrc = $candMd }
}
if ($mdSrc -and (Test-Path -LiteralPath (Join-Path $mdSrc 'markitdown'))) {
    $mdDst = Join-Path $appDst 'vendor\markitdown'
    if (Test-Path -LiteralPath $mdDst) { Remove-Item -LiteralPath $mdDst -Recurse -Force }
    Copy-Tree $mdSrc $mdDst
    Write-Host "[2/7] MarkItDown 文档转换引擎已入包：$mdSrc"
} else {
    Write-Host '[2/7] 未找到 MarkItDown 缓存，使用内置解析器回退（PDF 需安装 pdfplumber）'
}

# ---------------------------------------------------------------- 4. python runtime
$pyDst = Join-Path $payload 'runtime\python'
Copy-Tree $PythonRuntime $pyDst
$sitePackages = Join-Path $pyDst 'Lib\site-packages'
if (-not $SkipPip) {
    Write-Host '安装 Flask / markdown-it-py / Pygments 到嵌入 Python 3.12 …'
    & (Join-Path $pyDst 'python.exe') -m pip install --disable-pip-version-check --no-warn-script-location --no-cache-dir --retries 3 --timeout 45 -i 'https://pypi.tuna.tsinghua.edu.cn/simple' --target $sitePackages 'Flask>=3.0' 'markdown-it-py>=3.0' 'Werkzeug>=3.0' 'Pygments>=2.18'
    if ($LASTEXITCODE -ne 0) {
        Write-Host '清华镜像 pip 失败，切换默认源重试 …'
        & (Join-Path $pyDst 'python.exe') -m pip install --disable-pip-version-check --no-warn-script-location --no-cache-dir --retries 3 --timeout 45 --target $sitePackages 'Flask>=3.0' 'markdown-it-py>=3.0' 'Werkzeug>=3.0' 'Pygments>=2.18'
    }
    if ($LASTEXITCODE -ne 0) { throw 'pip install 失败' }
}
$lingoDst = Join-Path $sitePackages 'lingofuse'
if (Test-Path -LiteralPath $lingoDst) { Remove-Item -LiteralPath $lingoDst -Recurse -Force }
Copy-Tree $LingoFusePython $lingoDst
Copy-Item -LiteralPath (Join-Path $PSScriptRoot 'zwiki_model_dl.py') -Destination (Join-Path $payload 'runtime\zwiki_model_dl.py') -Force
Write-Host '[3/7] 嵌入 Python 运行时完成'

# ---------------------------------------------------------------- 5. llama runtime
$llamaDst = Join-Path $payload 'runtime\llama'
New-Item -ItemType Directory -Force -Path $llamaDst | Out-Null
Get-ChildItem -LiteralPath $LlamaRuntime -File | Where-Object {
    $_.Extension -ieq '.dll' -or $_.Name -ieq 'llama-server.exe' -or $_.Name -like 'LICENSE*'
} | ForEach-Object { Copy-Item -LiteralPath $_.FullName -Destination (Join-Path $llamaDst $_.Name) -Force }
Patch-Icon (Join-Path $llamaDst 'llama-server.exe') (Join-Path $iconsDir 'zwiki_llama.ico')
Write-Host '[4/7] llama.cpp 运行时完成'

# ---------------------------------------------------------------- 6. Z-AgentHub
$hubDst = Join-Path $payload 'runtime\Z-AgentHub\src'
Copy-Tree (Join-Path $ZAgentHubDir 'src') $hubDst
$hubLicDst = Join-Path $payload 'LICENSES\Z-AgentHub'
New-Item -ItemType Directory -Force -Path $hubLicDst | Out-Null
if (Test-Path -LiteralPath (Join-Path $ZAgentHubDir 'LICENSE')) {
    Copy-Item -LiteralPath (Join-Path $ZAgentHubDir 'LICENSE') -Destination (Join-Path $hubLicDst 'LICENSE') -Force
}
if (Test-Path -LiteralPath (Join-Path $ZAgentHubDir 'LICENSES')) {
    Copy-Tree (Join-Path $ZAgentHubDir 'LICENSES') $hubLicDst
}
Write-Host '[5/7] Z-AgentHub 源码快照完成'

# ---------------------------------------------------------------- 7. control center exe
$versionFile = Join-Path $build 'version_control.txt'
$vParts = @($version.Split('.')) + @('0', '0', '0')
$ver4 = "$($vParts[0]), $($vParts[1]), $($vParts[2]), $($vParts[3])"
$ver4Text = "$($vParts[0]).$($vParts[1]).$($vParts[2]).$($vParts[3])"
$vi = @"
VSVersionInfo(
  ffi=FixedFileInfo(filevers=($ver4), prodvers=($ver4), mask=0x3f, flags=0x0, OS=0x40004, fileType=0x1, subtype=0x0, date=(0, 0)),
  kids=[
    StringFileInfo([StringTable('080404b0', [
      StringStruct('CompanyName', 'Z-Series / PassByYou888'),
      StringStruct('FileDescription', 'zWiki-LF Control Center'),
      StringStruct('FileVersion', '$ver4Text'),
      StringStruct('InternalName', 'zWikiControl'),
      StringStruct('OriginalFilename', 'zWiki 控制中心.exe'),
      StringStruct('ProductName', 'zWiki-LF Wiki Information System'),
      StringStruct('ProductVersion', '$ver4Text')])]),
    VarFileInfo([VarStruct('Translation', [2052, 1200])])
  ]
)
"@
[System.IO.File]::WriteAllText($versionFile, $vi, (New-Object System.Text.UTF8Encoding($false)))
$pyiDist = Join-Path $build 'pyi\dist'
New-Item -ItemType Directory -Force -Path $pyiDist | Out-Null
$scriptPath = Join-Path $PSScriptRoot 'zwiki_control_center.py'
# GUI build: windowed subsystem, no console window at all. Headless CLI calls
# are delegated to the console twin (zWiki-ctl.exe) below.
$ciWork = Join-Path $build 'pyi\work_control'
$ciSpec = Join-Path $build 'pyi\spec_control'
New-Item -ItemType Directory -Force -Path $ciWork, $ciSpec | Out-Null
& $SystemPython -m PyInstaller --noconfirm --clean --onefile --windowed `
    --name 'zWiki 控制中心' --icon (Join-Path $iconsDir 'zwiki_control.ico') `
    --version-file $versionFile --distpath $pyiDist --workpath $ciWork --specpath $ciSpec `
    $scriptPath
if ($LASTEXITCODE -ne 0) { throw 'PyInstaller 构建控制中心失败' }
$controlExe = Join-Path $pyiDist 'zWiki 控制中心.exe'
if (-not (Test-Path -LiteralPath $controlExe)) { throw '未生成控制中心 EXE' }
Copy-Item -LiteralPath $controlExe -Destination (Join-Path $payload 'zWiki 控制中心.exe') -Force

# Console twin for headless CLI (--headless --status/--stop/--start-all --json)
$versionCtl = Join-Path $build 'version_ctl.txt'
$viCtl = $vi.Replace('zWiki-LF Control Center', 'zWiki-LF Control CLI').Replace('zWiki 控制中心.exe', 'zWiki-ctl.exe').Replace("'zWikiControl'", "'zWikiCtl'")
[System.IO.File]::WriteAllText($versionCtl, $viCtl, (New-Object System.Text.UTF8Encoding($false)))
$ctlWork = Join-Path $build 'pyi\work_ctl'
$ctlSpec = Join-Path $build 'pyi\spec_ctl'
New-Item -ItemType Directory -Force -Path $ctlWork, $ctlSpec | Out-Null
& $SystemPython -m PyInstaller --noconfirm --clean --onefile --console `
    --name 'zWiki-ctl' --icon (Join-Path $iconsDir 'zwiki_cli.ico') `
    --version-file $versionCtl --distpath $pyiDist --workpath $ctlWork --specpath $ctlSpec `
    $scriptPath
if ($LASTEXITCODE -ne 0) { throw 'PyInstaller 构建命令行控制工具失败' }
$ctlExe = Join-Path $pyiDist 'zWiki-ctl.exe'
if (-not (Test-Path -LiteralPath $ctlExe)) { throw '未生成 zWiki-ctl.exe' }
Copy-Item -LiteralPath $ctlExe -Destination (Join-Path $payload 'zWiki-ctl.exe') -Force
Write-Host '[6/7] 控制中心 EXE（窗口版）与 zWiki-ctl.exe（命令行版）构建完成'

# ---------------------------------------------------------------- 8. root files
$assetsDst = Join-Path $payload 'assets\icons'
New-Item -ItemType Directory -Force -Path $assetsDst | Out-Null
Copy-Item -Path (Join-Path $iconsDir '*.ico') -Destination $assetsDst -Force
Copy-Item -Path (Join-Path $iconsDir '*.png') -Destination $assetsDst -Force
$docsDst = Join-Path $payload 'docs'
if (Test-Path -LiteralPath $docsDst) { Remove-Item -LiteralPath $docsDst -Recurse -Force }
Copy-Tree (Join-Path $repo 'docs') $docsDst
foreach ($f in @('README.md', 'README_en.md', 'CHANGELOG.md', 'THIRD_PARTY_NOTICES.md', 'LICENSE')) {
    $src = Join-Path $repo $f
    if (Test-Path -LiteralPath $src) { Copy-Item -LiteralPath $src -Destination (Join-Path $payload $f) -Force }
}
[System.IO.File]::WriteAllText((Join-Path $payload 'VERSION'), "$version`r`n", (New-Object System.Text.UTF8Encoding($false)))
if (Test-Path -LiteralPath (Join-Path $repo 'LICENSES')) {
    Copy-Tree (Join-Path $repo 'LICENSES') (Join-Path $payload 'LICENSES')
}
# license copies gathered into LICENSES/lingofuse + llama notices
$lingLic = Join-Path $payload 'LICENSES\LingoFuse'
New-Item -ItemType Directory -Force -Path $lingLic | Out-Null
if ($LingoFuseLicense -and (Test-Path -LiteralPath $LingoFuseLicense)) {
    Copy-Item -LiteralPath $LingoFuseLicense -Destination (Join-Path $lingLic 'LICENSE') -Force
}
Copy-Item -LiteralPath (Join-Path $PSScriptRoot 'uninstall.ps1') -Destination (Join-Path $payload 'uninstall.ps1') -Force
Copy-Item -LiteralPath (Join-Path $PSScriptRoot 'install.ps1') -Destination (Join-Path $stage 'install.ps1') -Force
Copy-Item -LiteralPath (Join-Path $PSScriptRoot 'install.cmd') -Destination (Join-Path $stage 'install.cmd') -Force

# manifest (relative paths / sizes only, no secrets)
$manifestFiles = @()
$totalBytes = [int64]0
Get-ChildItem -LiteralPath $payload -Recurse -File | ForEach-Object {
    $totalBytes += $_.Length
    $manifestFiles += [ordered]@{ path = $_.FullName.Substring($payload.Length + 1).Replace('\', '/'); size = $_.Length }
}
$manifest = [ordered]@{
    product = 'zWiki-LF'; version = $version; built_at = (Get-Date).ToString('yyyy-MM-dd HH:mm:ss')
    file_count = $manifestFiles.Count
    total_bytes = $totalBytes
    files = $manifestFiles
}
[System.IO.File]::WriteAllText((Join-Path $payload 'install_manifest.json'),
    (ConvertTo-Json $manifest -Depth 5) + "`n", (New-Object System.Text.UTF8Encoding($false)))

# ---------------------------------------------------------------- 9. SFX installer
$sfxCache = Join-Path $repo 'installer\tools\7zS.sfx'
if (-not (Test-Path -LiteralPath $sfxCache)) {
    if (-not (Test-Path -LiteralPath $SfxStubSource)) {
        throw "未找到 7zS.sfx：请用 -SfxStubSource 指定一个包含 7zS.sfx 安装器 stub 的自解压 EXE（或预先放到 installer/tools/7zS.sfx）。7z.sfx 只解压、不执行安装脚本。"
    }
    New-Item -ItemType Directory -Force -Path (Split-Path -Parent $sfxCache) | Out-Null
    $srcBytes = [System.IO.File]::ReadAllBytes($SfxStubSource)
    $marker = [System.Text.Encoding]::ASCII.GetBytes(';!@Install@!UTF-8!')
    $offset = -1
    $limit = [Math]::Min($srcBytes.Length - $marker.Length, 524288)
    for ($i = 0; $i -lt $limit; $i++) {
        if ($srcBytes[$i] -eq $marker[0] -and $srcBytes[$i + 1] -eq $marker[1] -and
            $srcBytes[$i + 2] -eq $marker[2] -and $srcBytes[$i + 3] -eq $marker[3]) {
            $offset = $i; break
        }
    }
    if ($offset -le 0) { throw "无法从 $SfxStubSource 中定位 7zS.sfx 配置边界" }
    $stubBytes = New-Object byte[] $offset
    [Array]::Copy($srcBytes, 0, $stubBytes, 0, $offset)
    [System.IO.File]::WriteAllBytes($sfxCache, $stubBytes)
    Write-Host "从 $SfxStubSource 提取 7zS.sfx stub（$offset 字节）"
}
$sfxStub = Join-Path $build '7zS_zwiki.sfx'
Copy-Item -LiteralPath $sfxCache -Destination $sfxStub -Force
Patch-Icon $sfxStub (Join-Path $iconsDir 'zwiki_installer.ico')

$sfxConfigPath = Join-Path $stage 'sfx-config.txt'
$sfxConfig = @"
;!@Install@!UTF-8!
Title="zWiki-LF $version Setup / 安装程序"
BeginPrompt="Install zWiki-LF Wiki Information System $version? / 安装 zWiki-LF Wiki 信息系统 $version？\nIncludes Wiki server, desktop Studio / Submitter / Review, Z-AgentHub MCP and local model runtime.\n包含 Wiki 服务器、桌面编辑器/提交台/审核台、MarkItDown 文档转换引擎、Pygments 语法高亮、Z-AgentHub MCP 与本地模型运行时。\nInstalls per-user (no admin); the local model downloads on first run. / 安装到当前用户目录，无需管理员权限；首次运行自动下载本地模型。"
ExtractTitle="Extracting zWiki-LF / 正在解压 zWiki-LF 安装文件"
ExtractDialogText="Preparing installation files… / 正在准备安装文件…"
ExtractProgress="Extracting installation files… / 正在解压安装文件…"
CancelPrompt="Cancel installation? / 确定取消安装吗？"
RunProgram="install.cmd"
;!@InstallEnd@!
"@
[System.IO.File]::WriteAllText($sfxConfigPath, $sfxConfig, (New-Object System.Text.UTF8Encoding($false)))

$payloadArchive = Join-Path $build 'payload.7z'
Push-Location $stage
try {
    # -mf=off: no automatic BCJ filter (7z 26.x may pick ARM64 BCJ on some
    # builds, which the bundled 7zS.sfx module does not decode); pure LZMA2
    # is supported by the installer SFX stub.
    & $SevenZip a -t7z "-mx=$Compression" -mf=off -mmt=on $payloadArchive 'payload' 'install.cmd' 'install.ps1' | Select-Object -Last 2 | Out-Host
    if ($LASTEXITCODE -ne 0) { throw '7z 创建 payload 失败' }
} finally { Pop-Location }

$setupPath = Join-Path $OutputDir "zWiki-LF-Setup-$version.exe"
$out = [System.IO.File]::Create($setupPath)
try {
    foreach ($part in @($sfxStub, $sfxConfigPath, $payloadArchive)) {
        $in = [System.IO.File]::OpenRead($part)
        try { $in.CopyTo($out) } finally { $in.Dispose() }
    }
} finally { $out.Dispose() }
Write-Host "[7/7] 安装程序完成：$setupPath"

# ---------------------------------------------------------------- 10. portable zip
$portableRoot = Join-Path $build "portable\zWiki-LF-$version"
Copy-Tree $payload $portableRoot
[System.IO.File]::WriteAllText((Join-Path $portableRoot 'portable.flag'), "portable=1`r`n", (New-Object System.Text.UTF8Encoding($false)))
$portableZip = Join-Path $OutputDir "zWiki-LF-Portable-$version.zip"
if (Test-Path -LiteralPath $portableZip) { Remove-Item -LiteralPath $portableZip -Force }
Push-Location (Split-Path -Parent $portableRoot)
try {
    & $SevenZip a -tzip "-mx=$Compression" -mmt=on $portableZip "zWiki-LF-$version" | Select-Object -Last 2 | Out-Host
    if ($LASTEXITCODE -ne 0) { throw '7z 创建便携包失败' }
} finally { Pop-Location }

# ---------------------------------------------------------------- summary
Get-Item $setupPath, $portableZip | ForEach-Object {
    "{0}  {1:N1} MB" -f $_.FullName, ($_.Length / 1MB)
}