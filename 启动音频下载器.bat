@echo off
setlocal
cd /d "%~dp0"

if not exist "bili_audio_gui.py" (
    echo [X] 没有找到 bili_audio_gui.py，请把整个文件夹一起复制。
    pause
    exit /b 1
)

where pythonw >nul 2>&1
if errorlevel 1 goto use_python

start "" pythonw "%~dp0bili_audio_gui.py"
exit /b 0

:use_python
where python >nul 2>&1
if errorlevel 1 (
    echo [X] 没有找到 Python，请先运行 install.bat 或安装 Python 3.9+。
    pause
    exit /b 1
)
python "%~dp0bili_audio_gui.py"
if errorlevel 1 (
    echo.
    echo [X] 启动失败，上面是错误信息。
    pause
)
