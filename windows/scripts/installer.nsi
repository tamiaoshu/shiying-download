Unicode True
!include "MUI2.nsh"
Name "黑喵下崽"
VIProductVersion "${VERSION}.0"
VIAddVersionKey "ProductName" "黑喵下崽"
VIAddVersionKey "FileDescription" "黑喵下崽 Windows 安装程序"
VIAddVersionKey "FileVersion" "${VERSION}"
VIAddVersionKey "ProductVersion" "${VERSION}"
VIAddVersionKey "LegalCopyright" "HeiMiao"
!define MUI_ICON "${ICONFILE}"
!define MUI_UNICON "${ICONFILE}"
OutFile "${OUTFILE}"
InstallDir "$LOCALAPPDATA\Programs\ShiyingDownload"
RequestExecutionLevel user
SetCompressor /SOLID zlib
!define MUI_ABORTWARNING
!insertmacro MUI_PAGE_WELCOME
!insertmacro MUI_PAGE_DIRECTORY
!insertmacro MUI_PAGE_INSTFILES
!define MUI_FINISHPAGE_RUN "$INSTDIR\ShiyingDownload.exe"
!insertmacro MUI_PAGE_FINISH
!insertmacro MUI_UNPAGE_CONFIRM
!insertmacro MUI_UNPAGE_INSTFILES
!insertmacro MUI_LANGUAGE "SimpChinese"
Section "黑喵下崽"
 SetShellVarContext current
 SetOutPath "$INSTDIR"
 File /r "${APPDIR}/*"
 WriteUninstaller "$INSTDIR\Uninstall.exe"
 ; 只移除同一安装路径的旧版快捷方式，保留该目录下的其他文件。
 ReadRegStr $0 HKCU "Software\Microsoft\Windows\CurrentVersion\Uninstall\ShiyingDownload" "UninstallString"
 StrCmp $0 '$\"$INSTDIR\Uninstall.exe$\"' 0 keepOldShortcuts
 Delete "$DESKTOP\拾影下载.lnk"
 Delete "$SMPROGRAMS\拾影下载\拾影下载.lnk"
 RMDir "$SMPROGRAMS\拾影下载"
 keepOldShortcuts:
 CreateDirectory "$SMPROGRAMS\黑喵下崽"
 CreateShortcut "$SMPROGRAMS\黑喵下崽\黑喵下崽.lnk" "$INSTDIR\ShiyingDownload.exe"
 CreateShortcut "$DESKTOP\黑喵下崽.lnk" "$INSTDIR\ShiyingDownload.exe"
 WriteRegStr HKCU "Software\Microsoft\Windows\CurrentVersion\Uninstall\ShiyingDownload" "DisplayName" "黑喵下崽"
 WriteRegStr HKCU "Software\Microsoft\Windows\CurrentVersion\Uninstall\ShiyingDownload" "DisplayVersion" "${VERSION}"
 WriteRegStr HKCU "Software\Microsoft\Windows\CurrentVersion\Uninstall\ShiyingDownload" "UninstallString" '$\"$INSTDIR\Uninstall.exe$\"'
 WriteRegDWORD HKCU "Software\Microsoft\Windows\CurrentVersion\Uninstall\ShiyingDownload" "NoModify" 1
SectionEnd
Section "Uninstall"
 ReadRegStr $0 HKCU "Software\Google\Chrome\NativeMessagingHosts\com.shiying.download.browser" ""
 StrCmp $0 "$INSTDIR\resources\app\browser-link\host\host.json" 0 +2
 DeleteRegKey HKCU "Software\Google\Chrome\NativeMessagingHosts\com.shiying.download.browser"
 ReadRegStr $0 HKCU "Software\Microsoft\Edge\NativeMessagingHosts\com.shiying.download.browser" ""
 StrCmp $0 "$INSTDIR\resources\app\browser-link\host\host.json" 0 +2
 DeleteRegKey HKCU "Software\Microsoft\Edge\NativeMessagingHosts\com.shiying.download.browser"
 Delete "$DESKTOP\黑喵下崽.lnk"
 Delete "$SMPROGRAMS\黑喵下崽\黑喵下崽.lnk"
 RMDir "$SMPROGRAMS\黑喵下崽"
 !include "${UNINSTALLFILES}"
 DeleteRegKey HKCU "Software\Microsoft\Windows\CurrentVersion\Uninstall\ShiyingDownload"
 ; 保留用户下载、Cookie与设置，不删除个人数据。
SectionEnd
