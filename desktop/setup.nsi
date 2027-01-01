Unicode true
!include "MUI2.nsh"
!include "LogicLib.nsh"
Name "Business Acquisition Engine"
OutFile "..\dist\BAE-Setup.exe"
RequestExecutionLevel user
InstallDir "$LOCALAPPDATA\Programs\Khoding Technologies\BAE"
InstallDirRegKey HKCU "Software\Khoding Technologies\BAE" "Directory"
SetCompressor /SOLID lzma
SetCompressorDictSize 16
BrandingText "Khoding Technologies  |  Desktop RC"
VIProductVersion "0.9.2.2"
VIAddVersionKey "ProductName" "Business Acquisition Engine"
VIAddVersionKey "CompanyName" "Khoding Technologies"
VIAddVersionKey "FileDescription" "BAE per-user installer"
VIAddVersionKey "FileVersion" "0.9.2-rc.2"
VIAddVersionKey "LegalCopyright" "Khoding Technologies"
!define MUI_ICON "BAE.ico"
!define MUI_UNICON "BAE.ico"
!define MUI_ABORTWARNING
!define MUI_WELCOMEPAGE_TITLE "Business Acquisition Engine$\r$\nDesktop Edition"
!define MUI_WELCOMEPAGE_TEXT "Khoding Technologies • South Africa$\r$\n$\r$\nRelease candidate for evaluation. Requires Windows 11 x64 and Microsoft Edge. Close BAE and back up existing data before upgrading. Your workspace is stored separately from the program."
!insertmacro MUI_PAGE_WELCOME
!insertmacro MUI_PAGE_DIRECTORY
!insertmacro MUI_PAGE_INSTFILES
!define MUI_FINISHPAGE_RUN_NOTCHECKED
!define MUI_FINISHPAGE_RUN "$INSTDIR\BAE.exe"
!insertmacro MUI_PAGE_FINISH
!insertmacro MUI_UNPAGE_CONFIRM
!insertmacro MUI_UNPAGE_INSTFILES
!insertmacro MUI_LANGUAGE "English"
!define REG "Software\Microsoft\Windows\CurrentVersion\Uninstall\KhodingBAE"
!macro CheckClosed
  IfFileExists "$INSTDIR\BAE.exe" 0 ready
  ClearErrors
  FileOpen $0 "$INSTDIR\BAE.exe" a
  IfErrors busy
  FileClose $0
  Goto ready
busy:
  MessageBox MB_ICONSTOP "Close Business Acquisition Engine before continuing." /SD IDOK
  SetErrorLevel 2
  Abort
ready:
!macroend
Section
  SetShellVarContext current
  StrCmp $INSTDIR "$LOCALAPPDATA\Khoding Technologies\BAE" invalid
  IfFileExists "$INSTDIR\_internal\PIL\*.*" old 0
  IfFileExists "$INSTDIR\*.*" 0 empty
  IfFileExists "$INSTDIR\BAE.exe" 0 invalid
  IfFileExists "$INSTDIR\Uninstall.exe" empty invalid
old:
  MessageBox MB_ICONSTOP "Back up and uninstall the previous edition first. Then install in a new folder." /SD IDOK
  SetErrorLevel 4
  Abort
invalid:
  MessageBox MB_ICONSTOP "Choose a new empty program folder or the previous BAE installation." /SD IDOK
  SetErrorLevel 3
  Abort
empty:
  !insertmacro CheckClosed
  CreateDirectory "$LOCALAPPDATA\Khoding Technologies\BAE"
  FileOpen $1 "$LOCALAPPDATA\Khoding Technologies\BAE\setup.log" a
  FileSeek $1 0 END
  FileWrite $1 "Installing 0.9.2-rc.2$\r$\n"
  SetOutPath "$INSTDIR"
  SetOverwrite on
  File /r "..\dist\BAE\*"
  WriteUninstaller "$INSTDIR\Uninstall.exe"
  CreateShortCut "$DESKTOP\Business Acquisition Engine.lnk" "$INSTDIR\BAE.exe"
  CreateShortCut "$SMPROGRAMS\Business Acquisition Engine.lnk" "$INSTDIR\BAE.exe"
  CreateShortCut "$SMPROGRAMS\BAE - Check this PC.lnk" "$INSTDIR\BAE.exe" "--offline"
  CreateShortCut "$SMPROGRAMS\BAE - Test backup.lnk" "$INSTDIR\BAE.exe" "--migration"
  WriteRegStr HKCU "Software\Khoding Technologies\BAE" "Directory" "$INSTDIR"
  WriteRegStr HKCU "${REG}" "DisplayName" "Business Acquisition Engine"
  WriteRegStr HKCU "${REG}" "DisplayVersion" "0.9.2-rc.2"
  WriteRegStr HKCU "${REG}" "Publisher" "Khoding Technologies"
  WriteRegStr HKCU "${REG}" "DisplayIcon" "$INSTDIR\BAE.exe"
  WriteRegStr HKCU "${REG}" "UninstallString" '"$INSTDIR\Uninstall.exe"'
  WriteRegStr HKCU "${REG}" "QuietUninstallString" '"$INSTDIR\Uninstall.exe" /S'
  FileWrite $1 "Installation complete$\r$\n"
  FileClose $1
SectionEnd
Section "Uninstall"
  SetShellVarContext current
  !insertmacro CheckClosed
  Delete "$DESKTOP\Business Acquisition Engine.lnk"
  Delete "$SMPROGRAMS\Business Acquisition Engine.lnk"
  DeleteRegKey HKCU "${REG}"
  Delete "$SMPROGRAMS\BAE - Check this PC.lnk"
  Delete "$SMPROGRAMS\BAE - Test backup.lnk"
  DeleteRegKey HKCU "Software\Khoding Technologies\BAE"
  !include "..\build\remove.nsh"
  Delete "$INSTDIR\Uninstall.exe"
  RMDir "$INSTDIR"
SectionEnd
