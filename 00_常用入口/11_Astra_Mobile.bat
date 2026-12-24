@echo off
chcp 65001 >nul
setlocal
cd /d "%~dp0..\01_程序核心" || exit /b 1
call "%~dp0use_runtime.bat" || exit /b 1
python -B -X utf8 主窗口与设置/主窗口.py --mobile-readonly
pause
