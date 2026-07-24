@echo off
setlocal
cd /d "%~dp0"
sc config FlexcomMxoneCstaProxy start= auto obj= LocalSystem
if errorlevel 1 exit /b 1
reg add "HKLM\SYSTEM\CurrentControlSet\Services\FlexcomMxoneCstaProxy" /v DelayedAutoStart /t REG_DWORD /d 0 /f >nul
if errorlevel 1 exit /b 1
sc triggerinfo FlexcomMxoneCstaProxy delete >nul 2>&1
sc start FlexcomMxoneCstaProxy
if errorlevel 1 sc query FlexcomMxoneCstaProxy | find "RUNNING" >nul
if errorlevel 1 exit /b 1
endlocal
