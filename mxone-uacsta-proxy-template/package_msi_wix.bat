@echo off
setlocal
cd /d "%~dp0"

if not exist "dist\mxone-csta-proxy\mxone-csta-proxy.exe" (
  call build.bat
  if errorlevel 1 exit /b 1
)

where heat.exe >NUL 2>NUL
if errorlevel 1 (
  echo WiX Toolset v3 heat.exe was not found in PATH.
  echo Install WiX Toolset v3.11 and add its bin folder to PATH, then run this script again.
  exit /b 1
)

where candle.exe >NUL 2>NUL
if errorlevel 1 (
  echo WiX Toolset v3 candle.exe was not found in PATH.
  echo Install WiX Toolset v3.11 and add its bin folder to PATH, then run this script again.
  exit /b 1
)

where light.exe >NUL 2>NUL
if errorlevel 1 (
  echo WiX Toolset v3 light.exe was not found in PATH.
  echo Install WiX Toolset v3.11 and add its bin folder to PATH, then run this script again.
  exit /b 1
)

set "STAGE=installer\wix_stage"
set "OBJ=installer\wix_obj"
set "OUT=installer\Output"

if exist "%STAGE%" rmdir /s /q "%STAGE%"
if exist "%OBJ%" rmdir /s /q "%OBJ%"
if not exist "%OUT%" mkdir "%OUT%"
mkdir "%STAGE%"
mkdir "%OBJ%"

robocopy "dist\mxone-csta-proxy" "%STAGE%" /E >NUL
if errorlevel 8 exit /b 1

copy /Y "install_service.bat" "%STAGE%\install_service.bat" >NUL
copy /Y "uninstall_service.bat" "%STAGE%\uninstall_service.bat" >NUL
copy /Y "start_service.bat" "%STAGE%\start_service.bat" >NUL
copy /Y "stop_service.bat" "%STAGE%\stop_service.bat" >NUL
copy /Y "restart_service.bat" "%STAGE%\restart_service.bat" >NUL
copy /Y "write_config.bat" "%STAGE%\write_config.bat" >NUL
copy /Y "assets\flexcom_mxone_csta_proxy.ico" "%STAGE%\flexcom_mxone_csta_proxy.ico" >NUL

heat.exe dir "%STAGE%" ^
  -cg AppFiles ^
  -dr INSTALLFOLDER ^
  -srd ^
  -sreg ^
  -gg ^
  -var var.StageDir ^
  -out "%OBJ%\harvest.wxs"
if errorlevel 1 exit /b 1

candle.exe -arch x64 ^
  -dStageDir="%CD%\%STAGE%" ^
  -out "%OBJ%\\" ^
  "installer\wix\flexcom_mxone_csta_proxy.wxs" ^
  "%OBJ%\harvest.wxs"
if errorlevel 1 exit /b 1

light.exe ^
  -ext WixUtilExtension ^
  -out "%OUT%\Flexcom_MXONE_CSTA_Proxy.msi" ^
  "%OBJ%\flexcom_mxone_csta_proxy.wixobj" ^
  "%OBJ%\harvest.wixobj"
if errorlevel 1 exit /b 1

echo MSI created: %OUT%\Flexcom_MXONE_CSTA_Proxy.msi
echo.
echo Example install:
echo msiexec /i "%OUT%\Flexcom_MXONE_CSTA_Proxy.msi" MXONE_HOST=192.168.9.37 MXONE_CSTA_PORT=8882 SIP_LISTEN_PORT=5060

endlocal
