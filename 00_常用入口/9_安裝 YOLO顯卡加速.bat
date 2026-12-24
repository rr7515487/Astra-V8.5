@echo off
chcp 65001 >nul
setlocal
cd /d "%~dp0..\01_程序核心" || exit /b 1
python -I -B 连接与构建/环境安装.py --directml
if errorlevel 1 (
  echo 新环境未通过，未切换原环境。
  pause
  exit /b 1
)
pause
exit /b 0
