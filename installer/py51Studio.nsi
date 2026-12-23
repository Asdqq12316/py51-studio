; py51 Studio 安装包脚本（NSIS 3.x，Modern UI 2）
; 构建：  build_installer.bat  （即 makensis installer\py51Studio.nsi）
; 产物：  dist\py51Studio-Setup-1.2.0.exe
;
; 设计要点：
;   - 按用户安装（RequestExecutionLevel user），默认装到 %LOCALAPPDATA%\Programs\py51Studio，无需管理员权限
;   - 安装包内已包含完整程序（自带 Python 3.x 解释器与标准库、Qt/PySide6、pyserial、54 个内置库、
;     Web 服务前端与全部运行库），安装过程不联网、不装任何依赖，无需用户机器预装 Python
;   - 创建桌面版与「内网 Web 服务」快捷方式，注册“应用和功能”卸载项，附带卸载程序 uninstall.exe
;   - 支持静默安装/卸载：  Setup.exe /S [/D=安装目录]     uninstall.exe /S

Unicode true
ManifestDPIAware true
RequestExecutionLevel user

!include "MUI2.nsh"
!include "FileFunc.nsh"

!define APP_NAME        "py51 Studio"
!define APP_ID          "py51Studio"
!define APP_VERSION     "1.2.0"
!define APP_PUBLISHER   "py51 Studio"
!define APP_EXE         "py51Studio.exe"
!define APP_UNINSTALLER "uninstall.exe"
!define SOURCE_DIR      "..\dist\py51Studio"
!define ICON_FILE       "..\assets\py51.ico"
!define UNINST_KEY      "Software\Microsoft\Windows\CurrentVersion\Uninstall\${APP_ID}"

Name "${APP_NAME} ${APP_VERSION}"
OutFile "..\dist\py51Studio-Setup-${APP_VERSION}.exe"
InstallDir "$LOCALAPPDATA\Programs\${APP_ID}"
InstallDirRegKey HKCU "Software\${APP_ID}" "InstallDir"
BrandingText "${APP_NAME} ${APP_VERSION}"
ShowInstDetails show
ShowUninstDetails show
XPStyle on

; 最高压缩（LZMA 固实压缩），减小安装包体积
SetCompressor /SOLID lzma
SetCompressorDictSize 32

; ---------------- 界面 ----------------
!define MUI_ABORTWARNING
!define MUI_ICON   "${ICON_FILE}"
!define MUI_UNICON "${ICON_FILE}"

!define MUI_WELCOMEPAGE_TITLE "${APP_NAME} ${APP_VERSION} 安装向导"
!define MUI_WELCOMEPAGE_TEXT "本向导将把 ${APP_NAME} 安装到您的电脑。$\r$\n$\r$\n${APP_NAME} 是零依赖的一体化开发环境：安装包已自带 Python 3.x 解释器与标准库、Qt 图形界面库、pyserial 串口库、编译器、54 个内置库、离线 Web 前端与示例，无需另外安装或配置任何运行环境，也无需联网。$\r$\n$\r$\n可作为桌面 IDE 使用，也可一键启动内网 Web 服务，供局域网内浏览器远程操作。$\r$\n$\r$\n点击“下一步”继续。"

!insertmacro MUI_PAGE_WELCOME
!insertmacro MUI_PAGE_DIRECTORY
!insertmacro MUI_PAGE_INSTFILES

!define MUI_FINISHPAGE_TITLE "${APP_NAME} 安装完成"
!define MUI_FINISHPAGE_TEXT "${APP_NAME} ${APP_VERSION} 已成功安装到您的电脑。$\r$\n$\r$\n所有运行依赖（含 Python 解释器）都已随程序自带，现在即可直接使用：$\r$\n  · 编辑 MicroPython 风格 Python 代码，直接 import 54 个内置库$\r$\n  · F5 内置仿真运行 / F6 编译生成 STC 8051 的 Intel HEX / F7 串口烧录$\r$\n  · 通过开始菜单「启动内网 Web 服务」或命令行 py51Studio.exe --server 部署远程服务，$\r$\n    局域网内浏览器访问 http://本机IP:8765/ 即可操作，无需本地安装客户端"
!define MUI_FINISHPAGE_RUN "$INSTDIR\${APP_EXE}"
!define MUI_FINISHPAGE_RUN_TEXT "立即运行 ${APP_NAME}"
!insertmacro MUI_PAGE_FINISH

!insertmacro MUI_UNPAGE_CONFIRM
!insertmacro MUI_UNPAGE_INSTFILES

!insertmacro MUI_LANGUAGE "SimpChinese"

; ---------------- 版本信息 ----------------
VIProductVersion "${APP_VERSION}.0"
VIAddVersionKey /LANG=2052 "ProductName"      "${APP_NAME}"
VIAddVersionKey /LANG=2052 "FileDescription"  "${APP_NAME} 安装程序（零依赖）"
VIAddVersionKey /LANG=2052 "FileVersion"      "${APP_VERSION}"
VIAddVersionKey /LANG=2052 "ProductVersion"   "${APP_VERSION}"
VIAddVersionKey /LANG=2052 "CompanyName"      "${APP_PUBLISHER}"
VIAddVersionKey /LANG=2052 "LegalCopyright"   "MIT License"

; ---------------- 安装 ----------------
Section "py51 Studio 主程序（自带全部依赖）" SecMain
  SectionIn RO
  SetOutPath "$INSTDIR"
  SetOverwrite on
  ; 整个 onedir 程序目录：py51Studio.exe + _internal（Python/Qt/pyserial/运行库）
  File /r "${SOURCE_DIR}\*.*"
  File "..\README.md"
  WriteUninstaller "$INSTDIR\${APP_UNINSTALLER}"

  ; 快捷方式
  CreateDirectory "$SMPROGRAMS\${APP_NAME}"
  CreateShortcut "$SMPROGRAMS\${APP_NAME}\${APP_NAME}.lnk" "$INSTDIR\${APP_EXE}" "" "$INSTDIR\${APP_EXE}" 0 SW_SHOWNORMAL "" "Python → STC 8051 零依赖开发环境"
  CreateShortcut "$SMPROGRAMS\${APP_NAME}\启动内网 Web 服务.lnk" "$INSTDIR\${APP_EXE}" "--server" "$INSTDIR\${APP_EXE}" 0 SW_SHOWNORMAL "" "浏览器远程操作（http://本机IP:8765/）"
  CreateShortcut "$SMPROGRAMS\${APP_NAME}\卸载 ${APP_NAME}.lnk" "$INSTDIR\${APP_UNINSTALLER}" "" "$INSTDIR\${APP_UNINSTALLER}" 0
  CreateShortcut "$DESKTOP\${APP_NAME}.lnk" "$INSTDIR\${APP_EXE}" "" "$INSTDIR\${APP_EXE}" 0 SW_SHOWNORMAL "" "Python → STC 8051 零依赖开发环境"

  ; 安装信息（供安装程序自身与卸载程序定位）
  WriteRegStr HKCU "Software\${APP_ID}" "InstallDir" "$INSTDIR"
  WriteRegStr HKCU "Software\${APP_ID}" "Version" "${APP_VERSION}"

  ; 控制面板“应用和功能”卸载项
  WriteRegStr HKCU "${UNINST_KEY}" "DisplayName" "${APP_NAME}"
  WriteRegStr HKCU "${UNINST_KEY}" "DisplayVersion" "${APP_VERSION}"
  WriteRegStr HKCU "${UNINST_KEY}" "Publisher" "${APP_PUBLISHER}"
  WriteRegStr HKCU "${UNINST_KEY}" "DisplayIcon" "$INSTDIR\${APP_EXE}"
  WriteRegStr HKCU "${UNINST_KEY}" "InstallLocation" "$INSTDIR"
  WriteRegStr HKCU "${UNINST_KEY}" "UninstallString" '"$INSTDIR\${APP_UNINSTALLER}"'
  WriteRegStr HKCU "${UNINST_KEY}" "QuietUninstallString" '"$INSTDIR\${APP_UNINSTALLER}" /S'
  WriteRegDWORD HKCU "${UNINST_KEY}" "NoModify" 1
  WriteRegDWORD HKCU "${UNINST_KEY}" "NoRepair" 1
  ${GetSize} "$INSTDIR" "/S=0K" $0 $1 $2
  IntFmt $0 "0x%08X" $0
  WriteRegDWORD HKCU "${UNINST_KEY}" "EstimatedSize" "$0"
SectionEnd

; ---------------- 卸载 ----------------
Section "Uninstall"
  Delete "$DESKTOP\${APP_NAME}.lnk"
  Delete "$SMPROGRAMS\${APP_NAME}\${APP_NAME}.lnk"
  Delete "$SMPROGRAMS\${APP_NAME}\启动内网 Web 服务.lnk"
  Delete "$SMPROGRAMS\${APP_NAME}\卸载 ${APP_NAME}.lnk"
  RMDir "$SMPROGRAMS\${APP_NAME}"

  DeleteRegKey HKCU "${UNINST_KEY}"
  DeleteRegKey HKCU "Software\${APP_ID}"

  ; 删除安装目录（程序本身不往安装目录写数据；用户文件在 %LOCALAPPDATA%\py51Studio，予以保留）
  RMDir /r "$INSTDIR"
SectionEnd
