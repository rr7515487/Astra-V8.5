@echo off
chcp 65001 >nul
setlocal
cd /d "%~dp0..\01_程序核心" || exit /b 1
call "%~dp0use_runtime.bat" || exit /b 1
echo F12 = 緊急停止   F11 = 暫停/繼續
python 战斗与巡逻/核心运行.py
pause
