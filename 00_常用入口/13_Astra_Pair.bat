@echo off
chcp 65001 >nul
cd /d "%~dp0..\01_程序核心" || exit /b 1
call "%~dp0use_runtime.bat" || exit /b 1
python -B -X utf8 -m mobile85.pair
if errorlevel 1 pause
