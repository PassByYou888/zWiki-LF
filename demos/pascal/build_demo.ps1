# Build the Pascal / Lazarus desktop tools of zWiki-LF (demos\pascal).
#
#   powershell -ExecutionPolicy Bypass -File demos\pascal\build_demo.ps1 -ZCoreDir <dir-with-Z-core-units>
#
# -ZCoreDir (or env ZWIKI_ZCORE) points at a directory holding the Z core units
# (Z.Core.pas etc.) and *.inc files; they are copied to Temp\zcore for compilation.
# The ZSuite UI token units (shared with Z-AgentHub / Z-AgentChat) are copied
# from clients\pascal\zsuite. No LingoFuse runtime is needed: the tools talk
# plain HTTP to the zWiki-LF service (/api/health + /mcp).
# lazbuild.exe is taken from PATH or from -LazBuild (or env LAZBUILD).
param(
    [string]$ZCoreDir = $env:ZWIKI_ZCORE,
    [string]$LazBuild = $env:LAZBUILD
)
$ErrorActionPreference = 'Stop'
$root = Split-Path -Parent $MyInvocation.MyCommand.Path
$repo = Split-Path -Parent (Split-Path -Parent $root)
if (-not $LazBuild) {
    $cmd = Get-Command lazbuild.exe -ErrorAction SilentlyContinue
    if ($cmd) { $LazBuild = $cmd.Source } else { throw 'lazbuild.exe not found in PATH. Pass -LazBuild <path> or set LAZBUILD.' }
}

if (-not (Test-Path "$root\Temp\zcore\Z.Core.pas")) {
    if (-not $ZCoreDir -or -not (Test-Path $ZCoreDir)) {
        throw 'Z core units not found. Pass -ZCoreDir <dir> (or set ZWIKI_ZCORE) containing Z.Core.pas and *.inc.'
    }
    Write-Host "Copy Z core units from $ZCoreDir to Temp\zcore ..."
    New-Item -ItemType Directory -Force -Path "$root\Temp\zcore" | Out-Null
    Copy-Item (Join-Path $ZCoreDir '*.pas'), (Join-Path $ZCoreDir '*.inc') "$root\Temp\zcore" -Force
}
New-Item -ItemType Directory -Force -Path "$root\Common", "$root\Binary" | Out-Null

# clean stale LingoFuse-era units from Common so they can never be linked again
foreach ($stale in @('lingofuse_helper.pas','lingofuse_import.pas','Wiki.Protocol.pas','Wiki.Service.Manager.pas')) {
    if (Test-Path "$root\Common\$stale") { Remove-Item "$root\Common\$stale" -Force }
}
Copy-Item "$repo\clients\pascal\Wiki.*.pas" "$root\Common\" -Force
Copy-Item "$repo\clients\pascal\WikiDemo.Kit.pas" "$root\Common\" -Force
Copy-Item "$repo\clients\pascal\zsuite\ZSuite.UI.*.pas" "$root\Common\" -Force

$projects = @(
    '_1710_zWiki_Studio\zWiki_Studio.lpi',
    '_1711_zWiki_Submitter\zWiki_Submitter.lpi',
    '_1712_zWiki_Review\zWiki_Review.lpi'
)
$env:WIKI_LF_ROOT = $repo
Push-Location $root
try {
    foreach ($p in $projects) {
        & $LazBuild $p | Out-Host
        if ($LASTEXITCODE -ne 0) { throw "lazbuild failed: $p" }
    }
    Write-Host 'BUILD_OK'
} finally {
    Pop-Location
}
