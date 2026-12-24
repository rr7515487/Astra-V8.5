@echo off
if not exist "%~dp0..\01_程序核心\.astra-env\active.txt" exit /b 0
set "ASTRA_PY="
for /f "delims=" %%i in ('findstr /R /X "py-[0-9a-f][0-9a-f]*" "%~dp0..\01_程序核心\.astra-env\active.txt"') do set "ASTRA_PY=%%i"
if not defined ASTRA_PY exit /b 1
if not exist "%~dp0..\01_程序核心\.astra-env\%ASTRA_PY%\Scripts\python.exe" exit /b 1
set "PATH=%~dp0..\01_程序核心\.astra-env\%ASTRA_PY%\Scripts;%PATH%"
exit /b 0
