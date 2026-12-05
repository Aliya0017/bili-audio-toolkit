@echo off
chcp 65001 >nul
cd /d "%~dp0"

if not exist "bili_audio_gui.py" (
    echo [X] 找不到 bili_audio_gui.py，请把整个文件夹一起复制
    pause
    exit /b 1
)

where pythonw >nul 2>&1 && (start "" pythonw "bili_audio_gui.py") || (start "" python "bili_audio_gui.py")
