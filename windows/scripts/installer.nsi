Unicode True
!include "MUI2.nsh"
Name "拾影下载"
VIProductVersion "${VERSION}.0"
VIAddVersionKey "ProductName" "拾影下载"
VIAddVersionKey "FileDescription" "拾影下载 Windows 安装程序"
VIAddVersionKey "FileVersion" "${VERSION}"
VIAddVersionKey "ProductVersion" "${VERSION}"
VIAddVersionKey "LegalCopyright" "Shiying"
Icon "${ICONFILE}"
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
Section "拾影下载"
 SetShellVarContext current
 SetOutPath "$INSTDIR"
 File /r "${APPDIR}/*"
 WriteUninstaller "$INSTDIR\Uninstall.exe"
 CreateDirectory "$SMPROGRAMS\拾影下载"
 CreateShortcut "$SMPROGRAMS\拾影下载\拾影下载.lnk" "$INSTDIR\ShiyingDownload.exe"
 CreateShortcut "$DESKTOP\拾影下载.lnk" "$INSTDIR\ShiyingDownload.exe"
 WriteRegStr HKCU "Software\Microsoft\Windows\CurrentVersion\Uninstall\ShiyingDownload" "DisplayName" "拾影下载"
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
 Delete "$DESKTOP\拾影下载.lnk"
 RMDir /r "$SMPROGRAMS\拾影下载"
 !include "${UNINSTALLFILES}"
 DeleteRegKey HKCU "Software\Microsoft\Windows\CurrentVersion\Uninstall\ShiyingDownload"
 ; 保留用户下载、Cookie与设置，不删除个人数据。
SectionEnd
