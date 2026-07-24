@echo off
setlocal
cd /d "%~dp0"
sc stop FlexcomMxoneCstaProxy
timeout /t 2 /nobreak >nul
sc config FlexcomMxoneCstaProxy start= auto obj= LocalSystem
reg add "HKLM\SYSTEM\CurrentControlSet\Services\FlexcomMxoneCstaProxy" /v DelayedAutoStart /t REG_DWORD /d 0 /f >nul
sc triggerinfo FlexcomMxoneCstaProxy delete >nul 2>&1
sc start FlexcomMxoneCstaProxy
endlocal
