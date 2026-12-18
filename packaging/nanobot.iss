; nanobot WebUI installer (Inno Setup 7, user-scoped, no admin)
; - user picks install dir (default {localappdata}\nanobot, writable, no elevation)
; - optional Desktop / Start Menu shortcut (tasks)
; - install location registered via [Code] RegWriteStringValue (upgrade-safe, uninstall-clean)
; - optional PATH entry added by task (agent executable from any terminal)
; - uninstaller stops gateway first + registered in Add/Remove Programs

[Setup]
AppId={{0B2563B4-CE16-477A-851D-FD62FF26AA7A}
AppName=nanobot WebUI
AppVersion=0.5.5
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
OutputBaseFilename=nanobot-0.5.5-setup
DisableProgramGroupPage=yes
WizardStyle=modern

[Languages]
; 全中文界面: 语言文件随仓库打包(packaging/ChineseSimplified.isl), 相对本 iss 解析;
; 不依赖 runner 上 Inno 版本的系统语言文件(旧版 CI 因中文 isl 缺失构建失败);
; 中文向导配中文任务标签, 勾选框完整显示(0.5.0 中文向导实测效果)
Name: "chinesesimplified"; MessagesFile: "ChineseSimplified.isl"

[Tasks]
; 标签与中文界面一致; 勾选框完整显示
Name: "desktopicon"; Description: "创建桌面快捷方式"; GroupDescription: "快捷方式:"; Flags: checkedonce
Name: "startmenulink"; Description: "创建开始菜单快捷方式"; GroupDescription: "快捷方式:"; Flags: checkedonce
Name: "addpath"; Description: "将安装目录加入 PATH(可在任意终端运行 nanobot)"; GroupDescription: "命令行:"; Flags: checkedonce
; WebView2 运行时: 原生窗口壳依赖; 缺失时安装完成后静默运行随包的 bootstrapper
Name: "webview2runtime"; Description: "确保 WebView2 运行时(原生窗口壳需要, 主流系统已自带)"; GroupDescription: "运行环境:"; Flags: checkedonce

[InstallDelete]
; 升级安装前清场: 删除旧程序文件, 让新版全量复制, 杜绝旧版残留。
; 背景: [Files] 只做"复制", 同名文件覆盖 + 新增文件就位, 但旧版有而新版
; 已删除的文件(旧 .py 模块 / 旧静态资源 / 旧 .pyd)会永久残留 -- 上游每次
; 构建都删文件/改名, 残留会撑大体积, 更危险的是 _internal 里的幽灵模块
; 会被 import 命中, 出现"那个 bug 模块还在执行"的假像。
;
; 删除范围按 onedir 实际布局精确指定(只动程序文件, 用户数据不动):
;   {app}\_internal\          ← PyInstaller onedir 的全部程序文件与资源(最大头)
;   {app}\Nanobot.exe         ← 主 EXE(每次构建版本号会变, 一律替换)
;   {app}\webview2\MicrosoftEdgeWebview2Setup.exe  ← bootstrapper(每版都会重新带)
;
; 显式保留(勿删): webview2\nanobot\ (WebView2 用户 profile/缓存, 冷启动要
; 重建会慢)、launch.log(历史日志)、webui-errors.log(历史错误记录)、
; unins000.* (卸载信息, Inno 自己维护, 动了会导致无法卸载)。
; 用户配置/会话在 %USERPROFILE%\.nanobot\(home), 不在 {app} 内, 天然安全。
Type: filesandordirs; Name: "{app}\_internal"
Type: files; Name: "{app}\Nanobot.exe"
Type: files; Name: "{app}\webview2\MicrosoftEdgeWebview2Setup.exe"

[Files]
Source: "{SOURCE_DIR}\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs
Source: "{WEBVIEW2_SETUP}"; DestDir: "{app}\webview2"; Flags: ignoreversion

[Icons]
Name: "{autodesktop}\nanobot WebUI"; Filename: "{app}\Nanobot.exe"; WorkingDir: "{app}"; Tasks: desktopicon
Name: "{group}\启动 nanobot WebUI"; Filename: "{app}\Nanobot.exe"; WorkingDir: "{app}"; Tasks: startmenulink
Name: "{group}\卸载 nanobot WebUI"; Filename: "{uninstallexe}"

[Run]
Filename: "{app}\Nanobot.exe"; WorkingDir: "{app}"; Flags: nowait postinstall skipifsilent

[UninstallDelete]
Type: filesandordirs; Name: "{app}\*"
; WebView2 壳的用户数据(缓存/profile), 装默认目录时随 {app} 一起删; 自定义目录时独立兜底
Type: filesandordirs; Name: "{localappdata}\nanobot\webview2"

[Code]
const
  AppPathsKey = 'Software\Microsoft\Windows\CurrentVersion\App Paths\Nanobot';
  UninstallKey = 'Software\Microsoft\Windows\CurrentVersion\Uninstall\{0B2563B4-CE16-477A-851D-FD62FF26AA7A}_is1';

var
  AppStoppedOnce: Boolean;
  TaskAddPath: Boolean;
  TaskWebview2: Boolean;
  UninstCleanupDone: Boolean;
  { PATH 改动无需手动广播: 新开的终端进程读取注册表即生效;
    本版本不调用 BroadcastEnvVarChange(user32), 避免低权限下外部函数导入失败中止安装;
    UninstCleanupDone 用于幂等: CurUninstallStepChanged 与 DeinitializeUninstall
    可能都触发, 清理逻辑只能跑一次 }

procedure RegisterInstallLocation();
var
  AppDir: String;
begin
  AppDir := ExpandConstant('{app}');
  if RegWriteStringValue(HKCU, AppPathsKey, '', AppDir + '\Nanobot.exe') then
    RegWriteStringValue(HKCU, AppPathsKey, 'Path', AppDir);
  RegWriteStringValue(HKCU, UninstallKey, 'InstallLocation', AppDir);
end;

procedure UnregisterInstallLocation();
var
  AppDir: String;
begin
  AppDir := ExpandConstant('{app}');
  { App Paths\Nanobot 是本安装器专属键(名字空间独占), 卸载时无条件删两个值 }
  RegDeleteValue(HKCU, AppPathsKey, '');
  RegDeleteValue(HKCU, AppPathsKey, 'Path');
  { 空键则整删 }
  RegDeleteKeyIfEmpty(HKCU, AppPathsKey);
  { InstallLocation 同理 }
  RegDeleteValue(HKCU, UninstallKey, 'InstallLocation');
end;

procedure AddToPath();
var
  AppDir: String;
  PathVal: String;
begin
  AppDir := ExpandConstant('{app}');
  if not RegQueryStringValue(HKCU, 'Environment', 'Path', PathVal) then
    PathVal := '';
  if Pos(AppDir, PathVal) = 0 then begin
    if PathVal <> '' then PathVal := PathVal + ';';
    PathVal := PathVal + AppDir;
    RegWriteStringValue(HKCU, 'Environment', 'Path', PathVal);
  end;
end;

procedure RemoveFromPath();
var
  AppDir: String;
  PathVal: String;
  LeftPart: String;
  RightPart: String;
  SearchStr: String;
  Idx: Integer;
begin
  AppDir := ExpandConstant('{app}');
  if not RegQueryStringValue(HKCU, 'Environment', 'Path', PathVal) then Exit;
  SearchStr := AppDir + ';';
  Idx := Pos(SearchStr, PathVal);
  if Idx > 0 then begin
    LeftPart := Copy(PathVal, 1, Idx - 1);
    RightPart := Copy(PathVal, Idx + Length(SearchStr), Length(PathVal));
    PathVal := LeftPart + RightPart;
  end else begin
    SearchStr := AppDir;
    Idx := Pos(SearchStr, PathVal);
    if Idx > 0 then begin
      LeftPart := Copy(PathVal, 1, Idx - 1);
      RightPart := Copy(PathVal, Idx + Length(SearchStr), Length(PathVal));
      PathVal := LeftPart + RightPart;
    end;
  end;
  RegWriteStringValue(HKCU, 'Environment', 'Path', PathVal);
end;

procedure EnsureWebView2Runtime();
var
  ResultCode: Integer;
  W2Setup: String;
begin
  if not TaskWebview2 then
    Exit;
  if RegKeyExists(HKLM,
      'SOFTWARE\WOW6432Node\Microsoft\EdgeUpdate\Clients\{F3017226-FE2A-4295-8BDF-00C3A9A7E4C5}')
     or RegKeyExists(HKLM,
      'SOFTWARE\Microsoft\EdgeUpdate\Clients\{F3017226-FE2A-4295-8BDF-00C3A9A7E4C5}')
     or RegKeyExists(HKCU,
      'SOFTWARE\Microsoft\EdgeUpdate\Clients\{F3017226-FE2A-4295-8BDF-00C3A9A7E4C5}') then
    Exit;  { Evergreen Runtime already present }
  W2Setup := ExpandConstant('{app}\webview2\MicrosoftEdgeWebview2Setup.exe');
  { 静默装 WebView2 运行时: Evergreen Bootstrapper 是 Windows MS 风格安装器,
    命令行开关用单斜杠(/silent /install /norestart), 双横线 -- 不被识别会静默失败。
    最低权限安装(无管理员), bootstrapper 未提权时按 per-user 装并自动探测 x86/x64/arm64。 }
  Exec(W2Setup, '/silent /install /norestart', '', SW_HIDE, ewWaitUntilTerminated, ResultCode);
  Sleep(2000);
end;

procedure UninstallPrepareFileClose(FileName: String;
  var CanSkipIfFileNotFound: Boolean;
  var UsesAlwaysInstallElevated: Boolean);
var
  ResultCode: Integer;
begin
  if AppStoppedOnce then
    Exit;
  { onedir build: no venv/ subfolder exists - the EXE itself is the interpreter.
    Use Nanobot.exe -m nanobot gateway stop (entry shim translates the -m prefix). }
  Exec(ExpandConstant('{app}\Nanobot.exe'), '-m nanobot gateway stop',
       '', SW_HIDE, ewWaitUntilTerminated, ResultCode);
  Exec('taskkill', '/F /IM Nanobot.exe', '', SW_HIDE, ewWaitUntilTerminated, ResultCode);
  Sleep(1500);
  AppStoppedOnce := True;
end;

procedure CurStepChanged(CurStep: TSetupStep);
begin
  if CurStep = ssPostInstall then begin
    RegisterInstallLocation();
    if TaskAddPath then AddToPath();
    EnsureWebView2Runtime();
  end;
end;

procedure DeinitializeUninstall();
begin
  { 双保险: usUninstall 主钩子之外的兜底, 幂等由 UninstCleanupDone 保护 }
  if UninstCleanupDone then Exit;
  UninstCleanupDone := True;
  UnregisterInstallLocation();
  RemoveFromPath();
end;

procedure CurUninstallStepChanged(CurUninstallStep: TUninstallStep);
begin
  { 实测(静默卸载): usPostUninstall 不触发, 清理须挂 usUninstall(文件删除前) }
  if CurUninstallStep = usUninstall then begin
    if UninstCleanupDone then Exit;
    UninstCleanupDone := True;
    UnregisterInstallLocation();
    RemoveFromPath();
  end;
end;

procedure CurPageChanged(CurPageID: Integer);
begin
  if CurPageID = wpSelectTasks then
  begin
    TaskAddPath := WizardIsTaskSelected('addpath');
    TaskWebview2 := WizardIsTaskSelected('webview2runtime');
  end;
end;
