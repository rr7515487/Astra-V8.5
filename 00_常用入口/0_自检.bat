@echo off
chcp 65001 >nul
setlocal
cd /d "%~dp0..\01_程序核心" || exit /b 1
call "%~dp0use_runtime.bat" || exit /b 1
python -I -B 离线验证/离线自检.py
if errorlevel 1 exit /b 1
if /i "%~1"=="--offline" exit /b 0
echo 正在执行原版扩展自检...
python 离线验证/扩展自检.py
set "rc=%errorlevel%"
pause
exit /b %rc%
