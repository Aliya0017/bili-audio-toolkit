@echo off
setlocal
cd /d "%~dp0"

echo ============================================
echo   安装依赖（只需要跑一次）
echo ============================================
echo.

python --version >nul 2>&1
if errorlevel 1 (
    echo [X] 没找到 python，请先装 Python 3.9+ 并勾选 Add to PATH
    echo     下载地址：https://www.python.org/downloads/
    pause
    exit /b 1
)

python -m pip install -U -r requirements.txt
if errorlevel 1 (
    echo.
    echo [X] 安装失败。试试换国内镜像：
    echo     python -m pip install -U -r requirements.txt -i https://pypi.tuna.tsinghua.edu.cn/simple
    pause
    exit /b 1
)

echo.
echo [OK] 装好了。双击「启动音频下载器.bat」开始用。
pause
