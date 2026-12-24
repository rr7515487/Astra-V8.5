@echo off
chcp 65001 >nul
setlocal
cd /d "%~dp0..\01_程序核心" || exit /b 1
call "%~dp0use_runtime.bat" || exit /b 1
if /i "%~1"=="--offline-smoke" (
  python -B 主窗口与设置/主窗口.py --offline-smoke
  exit /b
)
start "" pythonw 主窗口与设置/主窗口.py
