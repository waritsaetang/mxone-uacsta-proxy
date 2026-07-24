@echo off
setlocal
cd /d "%~dp0"

sc stop FlexcomMxoneCstaProxy >nul 2>&1
sc delete FlexcomMxoneCstaProxy >nul 2>&1
timeout /t 3 /nobreak >nul

sc create FlexcomMxoneCstaProxy ^
  binPath= "\"%~dp0mxone-csta-proxy.exe\"" ^
  type= own ^
  start= auto ^
  obj= LocalSystem ^
  DisplayName= "Flexcom MX-ONE CSTA Proxy"
if errorlevel 1 exit /b 1

sc config FlexcomMxoneCstaProxy start= auto obj= LocalSystem
if errorlevel 1 exit /b 1

reg add "HKLM\SYSTEM\CurrentControlSet\Services\FlexcomMxoneCstaProxy" /v DelayedAutoStart /t REG_DWORD /d 0 /f >nul
if errorlevel 1 exit /b 1

sc description FlexcomMxoneCstaProxy "Mitel MX-ONE CSTA Proxy Service"
if errorlevel 1 exit /b 1

sc triggerinfo FlexcomMxoneCstaProxy delete >nul 2>&1
sc failure FlexcomMxoneCstaProxy reset= 86400 actions= restart/60000/restart/60000/restart/60000
if errorlevel 1 exit /b 1

endlocal
