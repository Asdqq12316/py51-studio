@echo off
chcp 65001 >nul
cd /d "%~dp0"
if not exist "py51Studio.exe" (
    echo 未找到 py51Studio.exe，请确认已解压完整的程序目录。
    pause
    exit /b 1
)
echo ============================================================
echo   py51 Studio 内网 Web 服务（自带 Python 环境，无需额外安装）
echo   启动后在同一内网用浏览器访问 http://本机IP:8765/
echo   可附加参数：--port 9000 --token 访问口令
echo   按 Ctrl+C 停止服务
echo ============================================================
echo.
py51Studio.exe --server %*
if errorlevel 1 pause
