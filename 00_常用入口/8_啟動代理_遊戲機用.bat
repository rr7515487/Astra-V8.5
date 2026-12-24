@echo off
chcp 65001 >nul
setlocal
cd /d "%~dp0..\01_程序核心" || exit /b 1
call "%~dp0use_runtime.bat" || exit /b 1
rem 在跑遊戲的那台電腦執行（請用系統管理員）
python 连接与构建/游戏机代理.py
pause
