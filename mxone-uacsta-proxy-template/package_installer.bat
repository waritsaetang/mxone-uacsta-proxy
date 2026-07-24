@echo off
setlocal
cd /d "%~dp0"

call build.bat
if errorlevel 1 exit /b 1

where ISCC.exe >NUL 2>NUL
if errorlevel 1 (
  echo Inno Setup compiler ISCC.exe was not found in PATH.
  echo Install Inno Setup and add it to PATH, then run this script again.
  exit /b 1
)

if exist "installer\Output\Flexcom_MXONE_CSTA_Proxy_Setup.exe" del /f /q "installer\Output\Flexcom_MXONE_CSTA_Proxy_Setup.exe"

ISCC.exe installer\flexcom_mxone_csta_proxy.iss
if errorlevel 1 exit /b 1

echo Installer created: installer\Output\Flexcom_MXONE_CSTA_Proxy_Setup.exe
endlocal
