#ifndef StageDir
  #error StageDir is required; use build_setup.py
#endif
#ifndef OutputDir
  #define OutputDir "..\.."
#endif

[Setup]
AppId={{626AC2C4-A08C-45FD-8DAC-C08E98383FE5}
AppName=意桥 IntentBridge
AppVersion=0.17.0-alpha.4
AppVerName=意桥 IntentBridge 0.17.0 Alpha 4
AppPublisher=IntentBridge
AppPublisherURL=https://github.com/CAl0ne/IntentBridge
DefaultDirName={localappdata}\Programs\IntentBridge
DefaultGroupName=IntentBridge
DisableProgramGroupPage=yes
DisableDirPage=no
PrivilegesRequired=lowest
SetupArchitecture=x64
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
MinVersion=10.0
OutputDir={#OutputDir}
OutputBaseFilename=IntentBridge-v0.17.0-alpha.4-Setup
SetupIconFile={#StageDir}\source\desktop\intake.ico
UninstallDisplayIcon={app}\需求助手.exe
Compression=lzma2
SolidCompression=yes
WizardStyle=modern
CloseApplications=yes
RestartApplications=no
UninstallLogging=yes
VersionInfoVersion=0.17.0.4

[Languages]
Name: "chinesesimp"; MessagesFile: "compiler:Languages\ChineseSimplified.isl"

[Messages]
WelcomeLabel2=安装意桥桌面程序、独立 Hook 运行环境和需求整理规则。%n%n无需另装 Python 或 Qt。保留其他 Hook、Codex 信任设置和聊天数据。%n%n请先安装并登录 Codex 桌面版。
FinishedLabel=意桥已安装，Hook 已通过运行检查。%n%n如果 Codex 提示 Hook 信任，请在 Codex 中确认；随后在 Codex 发起任务。需要补充时，请在原对话回答。

[Tasks]
Name: "desktopicon"; Description: "创建桌面快捷方式"; Flags: checkedonce

[Files]
Source: "{#StageDir}\app\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs
Source: "{#StageDir}\runtime\*"; DestDir: "{app}\runtime"; Flags: ignoreversion recursesubdirs createallsubdirs
Source: "{#StageDir}\source\*"; DestDir: "{app}\source"; Flags: ignoreversion recursesubdirs createallsubdirs
Source: "{#StageDir}\runtime\*"; DestDir: "{tmp}\intentbridge-probe"; Flags: dontcopy recursesubdirs createallsubdirs
Source: "{#StageDir}\source\installer\setup_bridge.py"; DestDir: "{tmp}\intentbridge-probe"; Flags: dontcopy

[Icons]
Name: "{group}\意桥 IntentBridge"; Filename: "{app}\需求助手.exe"; Parameters: "--data-dir ""{code:GetDataDir}"""; WorkingDir: "{app}"
Name: "{group}\安装与使用说明"; Filename: "{app}\source\docs\安装说明.md"
Name: "{group}\卸载意桥"; Filename: "{uninstallexe}"
Name: "{autodesktop}\意桥 IntentBridge"; Filename: "{app}\需求助手.exe"; Parameters: "--data-dir ""{code:GetDataDir}"""; WorkingDir: "{app}"; Tasks: desktopicon

[Run]
Filename: "{app}\需求助手.exe"; Parameters: "--data-dir ""{code:GetDataDir}"""; Description: "启动意桥 IntentBridge"; Flags: nowait postinstall skipifsilent

[UninstallDelete]
Type: files; Name: "{app}\setup-state.json"
Type: files; Name: "{app}\setup-result.txt"

[Code]
var
  CodexPage: TInputDirWizardPage;

function GetCodexHome(Param: String): String;
begin
  Result := CodexPage.Values[0];
end;

function GetDataDir(Param: String): String;
begin
  Result := AddBackslash(GetCodexHome('')) + 'hooks\codex-task-intake\progress-data';
end;

procedure InitializeWizard;
var
  DefaultHome: String;
begin
  DefaultHome := GetEnv('CODEX_HOME');
  if DefaultHome = '' then DefaultHome := AddBackslash(GetEnv('USERPROFILE')) + '.codex';
  DefaultHome := GetPreviousData('CodexHome', DefaultHome);
  CodexPage := CreateInputDirPage(wpSelectDir, 'Codex 数据目录',
    '选择当前 Codex 实际使用的数据目录',
    '将需求整理规则和 Hook 注册到此目录。不会修改信任权限；聊天数据会在卸载后保留。', False, '');
  CodexPage.Add('Codex 数据目录：');
  CodexPage.Values[0] := ExpandConstant('{param:CODEXHOME|' + DefaultHome + '}');
end;

procedure RegisterPreviousData(PreviousDataKey: Integer);
begin
  SetPreviousData(PreviousDataKey, 'CodexHome', GetCodexHome(''));
end;

function RunBridge(PythonPath, ScriptPath, Action, ReportPath: String; IncludeHome: Boolean): String;
var
  Params: String;
  ExitCode: Integer;
  ReportText: AnsiString;
begin
  Result := '';
  DeleteFile(ReportPath);
  Params := '-I -B "' + ScriptPath + '" ' + Action + ' --install-root "' + ExpandConstant('{app}') + '" --report "' + ReportPath + '"';
  if IncludeHome then Params := Params + ' --codex-home "' + GetCodexHome('') + '"';
  if not Exec(PythonPath, Params, '', SW_HIDE, ewWaitUntilTerminated, ExitCode) then
    Result := '无法启动安装配置程序：' + SysErrorMessage(ExitCode)
  else if ExitCode <> 0 then begin
    if LoadStringFromFile(ReportPath, ReportText) then Result := UTF8Decode(ReportText)
    else Result := '配置程序未成功完成，退出码：' + IntToStr(ExitCode);
  end;
end;

function PrepareToInstall(var NeedsRestart: Boolean): String;
begin
  ExtractTemporaryFiles('{tmp}\intentbridge-probe\*');
  Result := RunBridge(ExpandConstant('{tmp}\intentbridge-probe\python.exe'),
    ExpandConstant('{tmp}\intentbridge-probe\setup_bridge.py'), 'preflight',
    ExpandConstant('{tmp}\intentbridge-preflight.txt'), True);
end;

procedure CurStepChanged(CurStep: TSetupStep);
var
  ErrorText: String;
begin
  if CurStep = ssPostInstall then begin
    ErrorText := RunBridge(ExpandConstant('{app}\runtime\python.exe'),
      ExpandConstant('{app}\source\installer\setup_bridge.py'), 'install',
      ExpandConstant('{app}\setup-result.txt'), True);
    if ErrorText <> '' then RaiseException(ErrorText);
  end;
end;

procedure CurUninstallStepChanged(CurUninstallStep: TUninstallStep);
var
  ErrorText: String;
begin
  { This event runs after confirmation, before Inno deletes any files. }
  if CurUninstallStep = usUninstall then begin
    ErrorText := RunBridge(ExpandConstant('{app}\runtime\python.exe'),
      ExpandConstant('{app}\source\installer\setup_bridge.py'), 'uninstall',
      ExpandConstant('{tmp}\intentbridge-uninstall.txt'), False);
    if ErrorText <> '' then RaiseException(ErrorText + #13#10 + '已停止卸载，以免留下失效的 Hook。');
  end;
end;
