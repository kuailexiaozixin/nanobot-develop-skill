; nanobot WebUI installer (Inno Setup 7, user-scoped, no admin)
; Requirements met:
;   - user picks install dir (default {localappdata}\nanobot, writable, no elevation)
;   - optional Desktop shortcut (task)
;   - optional Start Menu shortcut (task)
;   - uninstaller registered in Add/Remove Programs + group link

[Setup]
AppId={{0B2563B4-CE16-477A-851D-FD62FF26AA7A}
AppName=nanobot WebUI
AppVersion=0.5.1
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
OutputBaseFilename=nanobot-0.5.1-setup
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

[Files]
Source: "{SOURCE_DIR}\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs

[Icons]
Name: "{autodesktop}\nanobot WebUI"; Filename: "{app}\Nanobot.exe"; WorkingDir: "{app}"; Tasks: desktopicon
Name: "{group}\启动 nanobot WebUI"; Filename: "{app}\Nanobot.exe"; WorkingDir: "{app}"; Tasks: startmenulink
Name: "{group}\卸载 nanobot WebUI"; Filename: "{uninstallexe}"

[Run]
Filename: "{app}\Nanobot.exe"; WorkingDir: "{app}"; Flags: nowait postinstall skipifsilent

[UninstallDelete]
Type: filesandordirs; Name: "{app}\*"
