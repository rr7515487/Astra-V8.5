@echo off
chcp 65001 >nul
setlocal
cd /d "%~dp0..\01_程序核心" || exit /b 1
call "%~dp0use_runtime.bat" || exit /b 1
rem Shared release whitelist; do not copy local files into dist.
python 连接与构建/打包发布.py
if errorlevel 1 exit /b 1
echo Release prepared.
pause
