; ZK License Manager - installer (Inno Setup 6). For the OWNER only.
#define AppName "AUREX HR PRO License Manager"
#define AppExe "AUREX_HR_PRO_License_Manager.exe"
#define AppVer "6.1.0"
#define AppPub "Osama Zidan - IT & Communication Technology"
#define ArabicIsl CompilerPath + "Languages\Arabic.isl"

[Setup]
AppId={{7D2E9A41-3C58-4F7B-A6D2-91B0E5C84F26}
AppName={#AppName}
AppVersion={#AppVer}
AppPublisher={#AppPub}
DefaultDirName={autopf}\AUREX HR PRO License Manager
DefaultGroupName={#AppName}
DisableProgramGroupPage=yes
UninstallDisplayName={#AppName}
UninstallDisplayIcon={app}\{#AppExe}
SetupIconFile=assets\manager.ico
WizardStyle=modern
WizardImageFile=assets\wizard_large.bmp
WizardSmallImageFile=assets\wizard_small.bmp
OutputDir=installer_output
OutputBaseFilename=AUREX_HR_PRO_License_Manager_Setup_{#AppVer}
Compression=lzma2/max
SolidCompression=yes
PrivilegesRequired=lowest
PrivilegesRequiredOverridesAllowed=dialog
ArchitecturesInstallIn64BitMode=x64compatible
CloseApplications=yes
RestartApplications=no
AllowNoIcons=yes

[Languages]
Name: "english"; MessagesFile: "compiler:Default.isl"
#if FileExists(ArabicIsl)
Name: "arabic"; MessagesFile: "{#ArabicIsl}"
#endif

[CustomMessages]
english.TaskDesktop=Create a Desktop icon
english.RunNow=Open AUREX HR PRO License Manager now
english.KeepKeys=Your owner key and customer records are kept in %APPDATA%\ZKLicenseManager.%n%nDo you want to DELETE them permanently?%n%nWARNING: without them you can no longer issue codes for programs already delivered. Choose No unless you have a backup.
arabic.TaskDesktop=إنشاء أيقونة على سطح المكتب
arabic.RunNow=فتح مدير التراخيص الآن
arabic.KeepKeys=مفتاحك الخاص وسجل عملائك محفوظان في %APPDATA%\ZKLicenseManager.%n%nهل تريد حذفهما نهائياً؟%n%nتحذير: بدونهما لن تستطيع إصدار أكواد للبرامج التي سلّمتها. اختر «لا» إلا إذا كانت لديك نسخة احتياطية.

[Tasks]
Name: "desktopicon"; Description: "{cm:TaskDesktop}"; GroupDescription: "{cm:AdditionalIcons}"

[InstallDelete]
; إزالة ملف واختصارات الاسم القديم فقط (البيانات في AppData لا تُلمس)
Type: files; Name: "{app}\ZKLicenseManager.exe"
Type: files; Name: "{autoprograms}\ZK License Manager.lnk"
Type: files; Name: "{autoprograms}\Uninstall ZK License Manager.lnk"
Type: files; Name: "{autodesktop}\ZK License Manager.lnk"

[Files]
Source: "dist_manager\{#AppExe}"; DestDir: "{app}"; Flags: ignoreversion

[Icons]
Name: "{autoprograms}\{#AppName}"; Filename: "{app}\{#AppExe}"; IconFilename: "{app}\{#AppExe}"
Name: "{autoprograms}\Uninstall {#AppName}"; Filename: "{uninstallexe}"
Name: "{autodesktop}\{#AppName}"; Filename: "{app}\{#AppExe}"; Tasks: desktopicon

[Run]
Filename: "{app}\{#AppExe}"; Description: "{cm:RunNow}"; Flags: nowait postinstall skipifsilent

[Code]
procedure KillApp();
var R: Integer;
begin
  Exec(ExpandConstant('{sys}\taskkill.exe'), '/f /im {#AppExe}', '', SW_HIDE, ewWaitUntilTerminated, R);
  Exec(ExpandConstant('{sys}\taskkill.exe'), '/f /im ZKLicenseManager.exe', '', SW_HIDE, ewWaitUntilTerminated, R);
end;

procedure CurStepChanged(CurStep: TSetupStep);
begin
  if CurStep = ssInstall then KillApp();
end;

function InitializeUninstall(): Boolean;
begin
  KillApp();
  Result := True;
end;

procedure CurUninstallStepChanged(CurUninstallStep: TUninstallStep);
begin
  if CurUninstallStep = usPostUninstall then
    if MsgBox(ExpandConstant('{cm:KeepKeys}'), mbConfirmation, MB_YESNO or MB_DEFBUTTON2) = IDYES then
      DelTree(ExpandConstant('{userappdata}\ZKLicenseManager'), True, True, True);
end;
