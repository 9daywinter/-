@echo off
chcp 65001 >nul
cd /d "%~dp0"
python -c "import tkinter" >nul 2>nul
if %errorlevel% equ 0 (
    python "%~dp0timetable_gui.py"
    if errorlevel 1 pause
    exit /b
)
py -3 -c "import tkinter" >nul 2>nul
if %errorlevel% equ 0 (
    py -3 "%~dp0timetable_gui.py"
    if errorlevel 1 pause
    exit /b
)
echo 无法启动：请使用包含 Tcl/Tk 的 Python 3.10 或更新版本。
echo 本工具不需要 pip 安装依赖，也不使用网络。
pause
