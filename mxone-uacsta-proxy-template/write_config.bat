@echo off
setlocal

set "INSTALL_DIR=%~1"
set "MXONE_HOST=%~2"
set "MXONE_CSTA_PORT=%~3"
set "SIP_LISTEN_PORT=%~4"

if "%MXONE_HOST%"=="" set "MXONE_HOST=127.0.0.1"
if "%MXONE_CSTA_PORT%"=="" set "MXONE_CSTA_PORT=8882"
if "%SIP_LISTEN_PORT%"=="" set "SIP_LISTEN_PORT=5060"

if not exist "%INSTALL_DIR%" mkdir "%INSTALL_DIR%"

(
  echo application:
  echo   name: Flexcom MX-ONE CSTA Proxy
  echo   version: 1.0.0
  echo.
  echo mxone:
  echo   host: %MXONE_HOST%
  echo   csta_port: %MXONE_CSTA_PORT%
  echo.
  echo sip:
  echo   listen_ip: 0.0.0.0
  echo   listen_port: %SIP_LISTEN_PORT%
) > "%INSTALL_DIR%\config.yaml"

endlocal
