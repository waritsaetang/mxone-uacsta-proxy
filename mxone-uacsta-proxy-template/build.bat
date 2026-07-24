@echo off
setlocal
cd /d "%~dp0"

echo Building Flexcom MX-ONE CSTA Proxy...
if not exist "assets\flexcom_mxone_csta_proxy.ico" (
  python tools\generate_icon.py
  if errorlevel 1 exit /b 1
)
echo Using icon: assets\flexcom_mxone_csta_proxy.ico

python -m pip install -r requirements-build.txt
if errorlevel 1 exit /b 1

python -m PyInstaller --noconfirm --clean --onedir --name mxone-csta-proxy ^
  --icon assets\flexcom_mxone_csta_proxy.ico ^
  --hidden-import win32timezone ^
  --hidden-import servicemanager ^
  --hidden-import win32service ^
  --hidden-import win32serviceutil ^
  --hidden-import win32event ^
  --hidden-import win32evtlog ^
  --hidden-import pythoncom ^
  --hidden-import pywintypes ^
  mxone_csta_proxy.py
if errorlevel 1 exit /b 1

python -m PyInstaller --noconfirm --clean --onefile --windowed --name config-tool ^
  --icon assets\flexcom_mxone_csta_proxy.ico ^
  config_tool.py
if errorlevel 1 exit /b 1

copy /Y "dist\config-tool.exe" "dist\mxone-csta-proxy\config-tool.exe"
if errorlevel 1 exit /b 1

if exist "assets\audio" (
  xcopy /E /I /Y "assets\audio" "dist\mxone-csta-proxy\assets\audio" >nul
  if errorlevel 1 exit /b 1
)

echo Build complete: dist\mxone-csta-proxy\mxone-csta-proxy.exe
endlocal
