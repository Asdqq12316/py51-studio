@echo off
chcp 65001 >nul
cd /d "%~dp0"

set "NSIS_EXE="
if exist "tools\nsis\makensis.exe" set "NSIS_EXE=tools\nsis\makensis.exe"
if not defined NSIS_EXE if defined NSIS_DIR if exist "%NSIS_DIR%\makensis.exe" set "NSIS_EXE=%NSIS_DIR%\makensis.exe"
if not defined NSIS_EXE if exist "%ProgramFiles(x86)%\NSIS\makensis.exe" set "NSIS_EXE=%ProgramFiles(x86)%\NSIS\makensis.exe"
if not defined NSIS_EXE if exist "%ProgramFiles%\NSIS\makensis.exe" set "NSIS_EXE=%ProgramFiles%\NSIS\makensis.exe"

if not defined NSIS_EXE (
    echo 未找到 NSIS（makensis.exe）。请安装 NSIS 3.x，或把便携版解压到 tools\nsis\。
    pause
    exit /b 1
)
if not exist "dist\py51Studio\py51Studio.exe" (
    echo 未找到 dist\py51Studio\py51Studio.exe，请先运行 build_exe.bat 生成可执行文件。
    pause
    exit /b 1
)

echo [1/2] 生成便携版 zip...
python tools\make_zip.py
if errorlevel 1 (
    echo 便携版 zip 生成失败
    pause
    exit /b 1
)

echo [2/2] 使用 NSIS 制作安装包（LZMA 固实压缩，约需 1~2 分钟）...
"%NSIS_EXE%" installer\py51Studio.nsi
if errorlevel 1 (
    echo 安装包制作失败，请查看上方日志
    pause
    exit /b 1
)

echo.
echo 安装包已生成： dist\py51Studio-Setup-1.1.1.exe
echo 便携版已生成： dist\py51Studio-win64.zip
pause
