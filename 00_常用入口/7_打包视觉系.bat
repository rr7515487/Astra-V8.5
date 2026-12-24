@echo off
chcp 65001 >nul
setlocal
cd /d "%~dp0..\01_程序核心" || exit /b 1
call "%~dp0use_runtime.bat" || exit /b 1
echo 正在打包 视觉系，约需 3~10 分钟，请不要关闭这个窗口...
python 连接与构建/打包发布.py
if errorlevel 1 exit /b 1
echo.
if exist release explorer release
pause
