@echo off
setlocal
cd /d "%~dp0"
mxone-csta-proxy.exe --uninstall-service
endlocal
