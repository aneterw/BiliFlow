[Setup]
#define MyAppVersion "0.5.2"
AppId={{8F1E7B9C-2A64-4D8E-9C3B-BiliFlow2026}
AppName=BiliFlow
AppVersion={#MyAppVersion}
AppPublisher=aneterw
DefaultDirName={localappdata}\Programs\BiliFlow
DisableProgramGroupPage=yes
OutputDir=dist
OutputBaseFilename=BiliFlowSetup-{#MyAppVersion}
SetupIconFile=assets\icon.ico
Compression=lzma2/max
SolidCompression=yes
WizardStyle=modern
PrivilegesRequired=lowest
CloseApplications=yes
UninstallDisplayIcon={app}\BiliFlow.exe

[Languages]
Name: "cht"; MessagesFile: "compiler:Languages\ChineseTraditional.isl"
Name: "chs"; MessagesFile: "compiler:Languages\ChineseSimplified.isl"
Name: "en"; MessagesFile: "compiler:Default.isl"

[Files]
Source: "dist\BiliFlow\*"; DestDir: "{app}"; Flags: recursesubdirs createallsubdirs ignoreversion; Excludes: "ffmpeg.exe,ffprobe.exe"
Source: "staging\ffmpeg.exe"; DestDir: "{app}"; Flags: ignoreversion
Source: "staging\ffprobe.exe"; DestDir: "{app}"; Flags: ignoreversion
Source: "MicrosoftEdgeWebview2Setup.exe"; DestDir: "{tmp}"; Flags: deleteafterinstall

[Icons]
Name: "{autoprograms}\BiliFlow"; Filename: "{app}\BiliFlow.exe"
Name: "{autodesktop}\BiliFlow"; Filename: "{app}\BiliFlow.exe"

[UninstallDelete]
Type: filesandordirs; Name: "{app}"
Type: filesandordirs; Name: "{userappdata}\pywebview"

[Run]
Filename: "{app}\BiliFlow.exe"; Description: "{cm:LaunchProgram,BiliFlow}"; Flags: nowait postinstall skipifsilent

[Code]
const
  WebView2Key = 'SOFTWARE\Microsoft\EdgeUpdate\Clients\{F3017226-FE2A-4295-8BDF-00C3A9A7E4C5}';
  WebView2KeyWow = 'SOFTWARE\WOW6432Node\Microsoft\EdgeUpdate\Clients\{F3017226-FE2A-4295-8BDF-00C3A9A7E4C5}';

function IsWebView2RuntimeInstalled: Boolean;
var
  Pv: String;
begin
  Result :=
    (RegQueryStringValue(HKLM, WebView2Key, 'pv', Pv) and (Pv <> '')) or
    (RegQueryStringValue(HKLM, WebView2KeyWow, 'pv', Pv) and (Pv <> '')) or
    (RegQueryStringValue(HKCU, WebView2Key, 'pv', Pv) and (Pv <> ''));
end;

procedure CurStepChanged(CurStep: TSetupStep);
var
  ResultCode: Integer;
begin
  if (CurStep = ssPostInstall) and (not IsWebView2RuntimeInstalled) then
    Exec(ExpandConstant('{tmp}\MicrosoftEdgeWebview2Setup.exe'), '/silent /install', '', SW_SHOW, ewWaitUntilTerminated, ResultCode);
end;

function ShouldSkipPage(PageID: Integer): Boolean;
begin
  Result := False;
end;
