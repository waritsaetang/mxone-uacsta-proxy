#define MyAppName "Flexcom MX-ONE CSTA Proxy"
#define MyAppVersion "1.0.3"
#define MyAppPublisher "Flexcom Co., Ltd."
#define MyAppExeName "mxone-csta-proxy.exe"

[Setup]
AppId={{6C9C8508-061A-4F40-9B6D-F0D229A26A13}
AppName={#MyAppName}
AppVersion={#MyAppVersion}
AppPublisher={#MyAppPublisher}
DefaultDirName={autopf}\Flexcom\MXONE CSTA Proxy
DefaultGroupName=Flexcom MX-ONE CSTA Proxy
DisableProgramGroupPage=yes
OutputDir=Output
OutputBaseFilename=Flexcom_MXONE_CSTA_Proxy_Setup
Compression=lzma
SolidCompression=yes
PrivilegesRequired=admin
ArchitecturesInstallIn64BitMode=x64
UninstallDisplayName={#MyAppName}
UninstallDisplayIcon={app}\{#MyAppExeName}
SetupIconFile=..\assets\flexcom_mxone_csta_proxy.ico

[Files]
Source: "..\dist\mxone-csta-proxy\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs
Source: "..\assets\flexcom_mxone_csta_proxy.ico"; DestDir: "{app}"; Flags: ignoreversion
Source: "..\assets\audio\*"; DestDir: "{app}\assets\audio"; Flags: ignoreversion recursesubdirs createallsubdirs
Source: "..\install_service.bat"; DestDir: "{app}"; Flags: ignoreversion
Source: "..\uninstall_service.bat"; DestDir: "{app}"; Flags: ignoreversion
Source: "..\start_service.bat"; DestDir: "{app}"; Flags: ignoreversion
Source: "..\stop_service.bat"; DestDir: "{app}"; Flags: ignoreversion
Source: "..\restart_service.bat"; DestDir: "{app}"; Flags: ignoreversion

[Dirs]
Name: "{app}\logs"

[Icons]
Name: "{group}\Configure"; Filename: "{app}\config-tool.exe"; IconFilename: "{app}\flexcom_mxone_csta_proxy.ico"
Name: "{group}\Start Service"; Filename: "{app}\start_service.bat"; IconFilename: "{app}\flexcom_mxone_csta_proxy.ico"
Name: "{group}\Stop Service"; Filename: "{app}\stop_service.bat"; IconFilename: "{app}\flexcom_mxone_csta_proxy.ico"
Name: "{group}\Restart Service"; Filename: "{app}\restart_service.bat"; IconFilename: "{app}\flexcom_mxone_csta_proxy.ico"
Name: "{group}\View Log"; Filename: "notepad.exe"; Parameters: """{app}\logs\proxy.log"""; IconFilename: "{app}\flexcom_mxone_csta_proxy.ico"
Name: "{group}\Uninstall"; Filename: "{uninstallexe}"; IconFilename: "{app}\flexcom_mxone_csta_proxy.ico"

[Run]
Filename: "{app}\install_service.bat"; Description: "Install Windows Service"; StatusMsg: "Installing Flexcom MX-ONE CSTA Proxy service..."; Flags: runhidden waituntilterminated
Filename: "{app}\start_service.bat"; Description: "Start Flexcom MX-ONE CSTA Proxy service"; StatusMsg: "Starting Flexcom MX-ONE CSTA Proxy service..."; Flags: postinstall runhidden waituntilterminated

[UninstallRun]
Filename: "{app}\stop_service.bat"; Flags: runhidden waituntilterminated
Filename: "{app}\uninstall_service.bat"; Flags: runhidden waituntilterminated

[Code]
var
  ConfigPage: TInputQueryWizardPage;

procedure InitializeWizard;
begin
  ConfigPage := CreateInputQueryPage(
    wpSelectDir,
    'Proxy Configuration',
    'Enter the customer-specific network settings.',
    'Only these values are required. Other settings use Flexcom defaults.'
  );
  ConfigPage.Add('MX-ONE IP Address:', False);
  ConfigPage.Add('MX-ONE CSTA Port:', False);
  ConfigPage.Add('SIP Listen Port:', False);
  ConfigPage.Values[1] := '8882';
  ConfigPage.Values[2] := '5060';
end;

function NextButtonClick(CurPageID: Integer): Boolean;
var
  CstaPort: Integer;
  SipPort: Integer;
begin
  Result := True;
  if CurPageID = ConfigPage.ID then
  begin
    if Trim(ConfigPage.Values[0]) = '' then
    begin
      MsgBox('MX-ONE IP Address is required.', mbError, MB_OK);
      Result := False;
      Exit;
    end;
    CstaPort := StrToIntDef(Trim(ConfigPage.Values[1]), -1);
    if (CstaPort <= 0) or (CstaPort > 65535) then
    begin
      MsgBox('MX-ONE CSTA Port must be between 1 and 65535.', mbError, MB_OK);
      Result := False;
      Exit;
    end;
    SipPort := StrToIntDef(Trim(ConfigPage.Values[2]), -1);
    if (SipPort <= 0) or (SipPort > 65535) then
    begin
      MsgBox('SIP Listen Port must be between 1 and 65535.', mbError, MB_OK);
      Result := False;
      Exit;
    end;
  end;
end;

procedure WriteProxyConfig;
var
  ConfigText: String;
begin
  ConfigText :=
    'application:' + #13#10 +
    '  name: Flexcom MX-ONE CSTA Proxy' + #13#10 +
    '  version: 1.0.3' + #13#10 +
    '' + #13#10 +
    'mxone:' + #13#10 +
    '  host: ' + Trim(ConfigPage.Values[0]) + #13#10 +
    '  csta_port: ' + Trim(ConfigPage.Values[1]) + #13#10 +
    '' + #13#10 +
    'sip:' + #13#10 +
    '  listen_ip: 0.0.0.0' + #13#10 +
    '  listen_port: ' + Trim(ConfigPage.Values[2]) + #13#10;
  SaveStringToFile(ExpandConstant('{app}\config.yaml'), ConfigText, False);
end;

procedure CurStepChanged(CurStep: TSetupStep);
begin
  if CurStep = ssPostInstall then
  begin
    ForceDirectories(ExpandConstant('{app}\logs'));
    WriteProxyConfig;
  end;
end;
