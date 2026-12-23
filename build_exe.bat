@echo off
chcp 65001 >nul
cd /d "%~dp0"
echo [1/3] 生成图标...
python tools\make_icon.py
echo [2/3] 使用 PyInstaller 打包（首次约需 1~3 分钟）...
python -m PyInstaller --noconfirm --clean py51Studio.spec
if errorlevel 1 (
    echo 打包失败，请查看上方日志
    pause
    exit /b 1
)
echo [3/3] 生成便携版 zip...
python tools\make_zip.py
if errorlevel 1 (
    echo 便携版 zip 生成失败
    pause
    exit /b 1
)
echo.
echo 可执行文件： dist\py51Studio\py51Studio.exe （目录版，启动快，自带全部依赖）
echo 内网 Web 服务：dist\py51Studio\start_server.bat （或 py51Studio.exe --server）
echo 便携压缩包： dist\py51Studio-win64.zip
echo 如需安装包，请继续运行 build_installer.bat
pause
