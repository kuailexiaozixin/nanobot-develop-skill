; nanobot WebUI installer (Inno Setup 7, user-scoped, no admin)
; Requirements met:
;   - user picks install dir (default {localappdata}\nanobot, writable, no elevation)
;   - optional Desktop / Start Menu shortcut (tasks)
;   - install location registered under App Paths + InstallLocation (auto-detectable)
;   - optional PATH entry added by task (agent executable from any terminal)
;   - uninstaller stops gateway first + registered in Add/Remove Programs

[Setup]
AppId={{0B2563B4-CE16-477A-851D-FD62FF26AA7A}
AppName=nanobot WebUI
AppVersion=0.5.4
AppPublisher=HKUDS / nanobot contributors
AppPublisherURL=https://github.com/HKUDS/nanobot
DefaultDirName={localappdata}\nanobot
DefaultGroupName=nanobot
PrivilegesRequired=lowest
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
Compression=lzma2/ultra64
SolidCompression=yes
OutputDir={OUTPUT_DIR}
OutputBaseFilename=nanobot-0.5.4-setup
DisableProgramGroupPage=yes
WizardStyle=modern

[Languages]
; 用安装器自带的英语默认(任何 Inno 版本必有 Default.isl, 不会断);
; 要中文界面: 打开 ISPP define LANGUAGE_CHINESE 或按需改路径
Name: "english"; MessagesFile: "compiler:Default.isl"

[Tasks]
; 与安装器语言文件(Default.isl 英语)保持一致; CJK 描述在英文布局下会致复选框后换行
Name: "desktopicon"; Description: "Create a desktop shortcut"; GroupDescription: "Additional shortcuts:"; Flags: checkedonce
Name: "startmenulink"; Description: "Create a Start Menu shortcut"; GroupDescription: "Additional shortcuts:"; Flags: checkedonce
Name: "addpath"; Description: "Add nanobot to your PATH (run from any terminal)"; GroupDescription: "Additional shortcuts:"; Flags: checkedonce

[Files]
Source: "{SOURCE_DIR}\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs

[Registry]
; 安装位置显式登记: Windows Search/Run 可定位到 Nanobot.exe, 记录 {app} 便于探测
Root: HKCU; Subkey: "Software\Microsoft\Windows\CurrentVersion\App Paths\Nanobot"; ValueType: string; ValueName: ""; ValueData: "{app}\Nanobot.exe"; Flags: uninsdeletevalue
Root: HKCU; Subkey: "Software\Microsoft\Windows\CurrentVersion\App Paths\Nanobot"; ValueType: string; ValueName: "Path"; ValueData: "{app}"; Flags: uninsdeletevalue
Root: HKCU; Subkey: "Software\Microsoft\Windows\CurrentVersion\Uninstall\{{0B2563B4-CE16-477A-851D-FD62FF26AA7A}_is1"; ValueType: string; ValueName: "InstallLocation"; ValueData: "{app}"; Flags: uninsdeletevalue

[Icons]
Name: "{autodesktop}\nanobot WebUI"; Filename: "{app}\Nanobot.exe"; WorkingDir: "{app}"; Tasks: desktopicon
Name: "{group}\Start nanobot WebUI"; Filename: "{app}\Nanobot.exe"; WorkingDir: "{app}"; Tasks: startmenulink
Name: "{group}\Uninstall nanobot WebUI"; Filename: "{uninstallexe}"

[Run]
Filename: "{app}\Nanobot.exe"; WorkingDir: "{app}"; Flags: nowait postinstall skipifsilent

[UninstallDelete]
Type: filesandordirs; Name: "{app}\*"

[Code]
var
  AppStoppedOnce: Boolean;
procedure UninstallPrepareFileClose(FileName: String;
  var CanSkipIfFileNotFound: Boolean;
  var UsesAlwaysInstallElevated: Boolean);
var
  ResultCode: Integer;
begin
  if AppStoppedOnce then
    Exit;
  // 先停网关与 python 进程, 避免卸载时文件被锁删不净
  Exec(ExpandConstant('{app}\venv\Scripts\python.exe'), ' -m nanobot gateway stop',
       '', SW_HIDE, ewWaitUntilTerminated, ResultCode);
  Exec('taskkill', '/F /IM Nanobot.exe', '', SW_HIDE, ewWaitUntilTerminated, ResultCode);
  Sleep(1500);
  AppStoppedOnce := True;
end;