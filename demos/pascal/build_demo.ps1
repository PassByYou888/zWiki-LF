# Build the Pascal / Lazarus demos of zWiki-LF (demos\pascal).
#
#   powershell -ExecutionPolicy Bypass -File demos\pascal\build_demo.ps1 -ZCoreDir <dir-with-Z-core-units>
#
# -ZCoreDir (or env ZWIKI_ZCORE) points at a directory holding the Z core units
# (Z.Core.pas etc.) and *.inc files; they are copied to Temp\zcore for compilation.
# LingoFuse runtime DLLs are copied from <repo>\deploy\ into Binary\ when present.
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
    if ($cmd) { $LazBuild = $cmd.Source } else { $LazBuild = 'lazbuild.exe' }
}

if (-not (Test-Path "$root\Temp\zcore\Z.Core.pas")) {
    if (-not $ZCoreDir -or -not (Test-Path $ZCoreDir)) {
        throw 'Z core units not found. Pass -ZCoreDir <dir> (or set ZWIKI_ZCORE) containing Z.Core.pas and *.inc.'
    }
    Write-Host "Copy Z core units from $ZCoreDir to Temp\zcore ..."
    New-Item -ItemType Directory -Force -Path "$root\Temp\zcore" | Out-Null
    Copy-Item (Join-Path $ZCoreDir '*.pas'), (Join-Path $ZCoreDir '*.inc') "$root\Temp\zcore" -Force
}
New-Item -ItemType Directory -Force -Path "$root\Common", "$root\Binary", "$root\screenshots" | Out-Null
Copy-Item "$repo\clients\pascal\Wiki.*.pas" "$root\Common\" -Force
Copy-Item "$repo\clients\pascal\WikiDemo.Kit.pas" "$root\Common\" -Force
Copy-Item "$repo\clients\pascal\lingofuse_helper.pas", "$repo\clients\pascal\lingofuse_import.pas" "$root\Common\" -Force

if (Test-Path "$repo\deploy") {
    Get-ChildItem "$repo\deploy\*.dll" | ForEach-Object {
        if (-not (Test-Path "$root\Binary\$($_.Name)")) { Copy-Item $_.FullName "$root\Binary\" }
    }
}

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