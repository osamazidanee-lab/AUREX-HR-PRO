; ZK Attendance Pro - Windows installer (Inno Setup 6).  Compile: build.bat does it automatically,
; or open this file in Inno Setup and press F9.
#define AppName "ZK Attendance Pro"
#define AppVer "3.1.0"
#define AppPub "Osama Zidan - IT & Communication Technology"
#define ArabicIsl CompilerPath + "Languages\Arabic.isl"

[Setup]
AppId={{B6F1C2E4-5A3D-4E8B-9C71-2F0D6A4E7B13}
AppName={#AppName}
AppVersion={#AppVer}
AppPublisher={#AppPub}
DefaultDirName={autopf}\ZKAttendancePro
DefaultGroupName={#AppName}
DisableProgramGroupPage=yes
UninstallDisplayName={#AppName}
UninstallDisplayIcon={app}\ZKAttendance.exe
SetupIconFile=assets\logo.ico
WizardStyle=modern
WizardImageFile=assets\wizard_large.bmp
WizardSmallImageFile=assets\wizard_small.bmp
OutputDir=installer_output
OutputBaseFilename=ZKAttendance_Setup_{#AppVer}
Compression=lzma2/max
SolidCompression=yes
PrivilegesRequired=admin
ArchitecturesInstallIn64BitMode=x64compatible
CloseApplications=yes
RestartApplications=no
AllowNoIcons=yes
SetupLogging=yes

[Languages]
Name: "english"; MessagesFile: "compiler:Default.isl"
#if FileExists(ArabicIsl)
Name: "arabic"; MessagesFile: "{#ArabicIsl}"
#endif

[CustomMessages]
english.TaskDesktop=Create a Desktop icon
english.TaskUninstallIcon=Create an "Uninstall" icon on the Desktop
english.TaskFirewall=Block inbound network connections to the program (extra protection)
english.RunNow=Run ZK Attendance Pro now
english.DeleteData=Do you also want to permanently delete the program data (database, backups, settings)?%n%nChoose No to keep the data so a later reinstall continues where you stopped.
arabic.TaskDesktop=إنشاء أيقونة على سطح المكتب
arabic.TaskUninstallIcon=إنشاء أيقونة «إزالة البرنامج» على سطح المكتب
arabic.TaskFirewall=منع الاتصالات الواردة للبرنامج (حماية إضافية)
arabic.RunNow=تشغيل ZK Attendance Pro الآن
arabic.DeleteData=هل تريد أيضاً حذف بيانات البرنامج نهائياً (قاعدة البيانات والنسخ والإعدادات)؟%n%nاختر «لا» للإبقاء على البيانات لتكمل من حيث توقفت عند إعادة التثبيت.

[Tasks]
Name: "desktopicon"; Description: "{cm:TaskDesktop}"; GroupDescription: "{cm:AdditionalIcons}"
Name: "uninstallicon"; Description: "{cm:TaskUninstallIcon}"; GroupDescription: "{cm:AdditionalIcons}"
Name: "firewall"; Description: "{cm:TaskFirewall}"; GroupDescription: "Security"

[Files]
Source: "dist\ZKAttendance.exe"; DestDir: "{app}"; Flags: ignoreversion
Source: "assets\uninstall.ico"; DestDir: "{app}"; Flags: ignoreversion

[Icons]
Name: "{autoprograms}\{#AppName}"; Filename: "{app}\ZKAttendance.exe"
Name: "{autoprograms}\Uninstall {#AppName}"; Filename: "{uninstallexe}"; IconFilename: "{app}\uninstall.ico"
Name: "{autodesktop}\{#AppName}"; Filename: "{app}\ZKAttendance.exe"; Tasks: desktopicon
Name: "{autodesktop}\Uninstall {#AppName}"; Filename: "{uninstallexe}"; IconFilename: "{app}\uninstall.ico"; Tasks: uninstallicon

[InstallDelete]
Type: files; Name: "{userdesktop}\ZKAttendance.exe"
Type: files; Name: "{commondesktop}\ZKAttendance.exe"

[Run]
Filename: "{sys}\netsh.exe"; Parameters: "advfirewall firewall delete rule name=""ZKAttendance block inbound"""; Flags: runhidden; Tasks: firewall
Filename: "{sys}\netsh.exe"; Parameters: "advfirewall firewall add rule name=""ZKAttendance block inbound"" dir=in action=block program=""{app}\ZKAttendance.exe"" enable=yes profile=any"; Flags: runhidden; Tasks: firewall
Filename: "{app}\ZKAttendance.exe"; Description: "{cm:RunNow}"; Flags: nowait postinstall skipifsilent

[UninstallRun]
Filename: "{sys}\netsh.exe"; Parameters: "advfirewall firewall delete rule name=""ZKAttendance block inbound"""; Flags: runhidden; RunOnceId: "DelFw"

[Code]
const
  AppKey = 'Software\Microsoft\Windows\CurrentVersion\Uninstall\{B6F1C2E4-5A3D-4E8B-9C71-2F0D6A4E7B13}_is1';

procedure KillApp();
var R: Integer;
begin
  Exec(ExpandConstant('{sys}\taskkill.exe'), '/f /im ZKAttendance.exe', '', SW_HIDE, ewWaitUntilTerminated, R);
end;

function TryUninstall(Root: Integer): Boolean;
var S: String; R: Integer;
begin
  Result := False;
  if RegQueryStringValue(Root, AppKey, 'UninstallString', S) then
  begin
    S := RemoveQuotes(S);
    if FileExists(S) then
    begin
      Exec(S, '/VERYSILENT /SUPPRESSMSGBOXES /NORESTART', '', SW_HIDE, ewWaitUntilTerminated, R);
      Sleep(2500);
      Result := True;
    end;
  end;
end;

procedure RemovePrevious();
var Found: Boolean;
begin
  KillApp();
  Found := TryUninstall(HKLM64);
  if TryUninstall(HKLM32) then Found := True;
  if TryUninstall(HKCU) then Found := True;
  { بقايا نسخ قديمة بلا مُزيل }
  DeleteFile(ExpandConstant('{userdesktop}\ZKAttendance.exe'));
  DeleteFile(ExpandConstant('{commondesktop}\ZKAttendance.exe'));
  DeleteFile(ExpandConstant('{autopf}\ZKAttendance\ZKAttendance.exe'));
  DeleteFile(ExpandConstant('{autopf}\ZKAttendancePro\ZKAttendance.exe'));
  if Found and (not WizardSilent) then
    Log('Previous version removed (data kept).');
end;

function InitializeSetup(): Boolean;
begin
  Result := True;
end;

procedure CurStepChanged(CurStep: TSetupStep);
begin
  if CurStep = ssInstall then RemovePrevious();
end;

function InitializeUninstall(): Boolean;
begin
  KillApp();
  Result := True;
end;

procedure CurUninstallStepChanged(CurUninstallStep: TUninstallStep);
begin
  if CurUninstallStep = usPostUninstall then
  begin
    if (not UninstallSilent()) and
       (MsgBox(ExpandConstant('{cm:DeleteData}'), mbConfirmation, MB_YESNO or MB_DEFBUTTON2) = IDYES) then
    begin
      DelTree(ExpandConstant('{userappdata}\ZKAttendancePro3'), True, True, True);
      DelTree(ExpandConstant('{userappdata}\ZKAttendancePro'), True, True, True);
    end;
  end;
end;
