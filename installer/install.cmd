@echo off
chcp 65001 >nul
powershell.exe -NoProfile -ExecutionPolicy Bypass -File "%~dp0install.ps1" %* > "%TEMP%\zWiki-LF-install.log" 2>&1
set "RC=%errorlevel%"
if not "%RC%"=="0" (
  powershell.exe -NoProfile -ExecutionPolicy Bypass -Command "try { Add-Type -AssemblyName PresentationFramework; [System.Windows.MessageBox]::Show('zWiki-LF install failed. Log: ' + $env:TEMP + '\zWiki-LF-install.log', 'zWiki-LF Setup') | Out-Null } catch {}"
)
exit /b %RC%