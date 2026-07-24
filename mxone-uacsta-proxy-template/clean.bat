@echo off
setlocal
cd /d "%~dp0"

if exist build rmdir /S /Q build
if exist dist rmdir /S /Q dist
if exist installer\Output rmdir /S /Q installer\Output
del /Q *.spec 2>NUL

echo Clean complete.
endlocal
