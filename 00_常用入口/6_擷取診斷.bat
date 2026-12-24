@echo off
chcp 65001 >nul
setlocal
cd /d "%~dp0..\01_程序核心" || exit /b 1
call "%~dp0use_runtime.bat" || exit /b 1
echo 測試前請讓 MapleBot 介面蓋住遊戲的一部分（但遊戲不要最小化）
echo.
python 配置与维护/诊断截图.py
echo.
pause
