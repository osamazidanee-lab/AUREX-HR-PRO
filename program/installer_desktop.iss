; AUREX_HR_PRO - Windows installer (Inno Setup 6).  Compile: build.bat does it automatically,
; or open this file in Inno Setup and press F9.
#define AppName "AUREX HR PRO"
#define AppVer "100.31.0"
#define AppPub "Osama Zidan - IT & Communication Technology"
#define ArabicIsl CompilerPath + "Languages\Arabic.isl"
; 100.31.0: المثبّت عربي فقط (بلا إنجليزي) — الإنجليزي يبقى احتياطاً فقط إن لم يجد المترجم ملف العربي
#if FileExists(ArabicIsl)
  #define HAVE_AR
#endif

[Setup]
AppId={{C4A8E7D2-61B5-4F93-8E0A-5D3B7C192F84}
AppName={#AppName}
AppVersion={#AppVer}
AppVerName=AUREX HR PRO {#AppVer} - IT-OSAMA ZIDAN
AppCopyright=IT-OSAMA ZIDAN
AppPublisher={#AppPub}
DefaultDirName={autopf}\AUREX_HR_PRO
DefaultGroupName={#AppName}
DisableProgramGroupPage=yes
UninstallDisplayName={#AppName}
UninstallDisplayIcon={app}\AUREX_HR_PRO.exe
SetupIconFile=assets\oz_logo.ico
WizardStyle=modern
WizardResizable=no
ShowLanguageDialog=no
WizardImageFile=assets\oz_wizard_large.bmp
WizardSmallImageFile=assets\oz_wizard_small.bmp
OutputDir=installer_output
#ifdef LEGACY
; 100.15.1: نسخة Windows Server 2016 / Windows 10 قبل 1809 (مكتبة واجهة متوافقة) — تعمل أيضاً على الأحدث
OutputBaseFilename=AUREX_HR_PRO_Setup_{#AppVer}_Server2016
#else
OutputBaseFilename=AUREX_HR_PRO_Setup_{#AppVer}
#endif
MinVersion=10.0.14393
Compression=lzma2/max
SolidCompression=yes
PrivilegesRequired=admin
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
CloseApplications=yes
RestartApplications=no
AllowNoIcons=yes
SetupLogging=yes

[Languages]
#ifdef HAVE_AR
Name: "arabic"; MessagesFile: "{#ArabicIsl}"
#else
Name: "english"; MessagesFile: "compiler:Default.isl"
#endif

[CustomMessages]
#ifdef HAVE_AR
arabic.TaskDesktop=إنشاء أيقونة على سطح المكتب
arabic.TaskUninstallIcon=إنشاء أيقونة «إزالة البرنامج» على سطح المكتب
arabic.RunNow=تشغيل AUREX_HR_PRO الآن
arabic.NetGroup=دور هذا الجهاز في الشبكة:
arabic.NetSingle=جهاز منفرد (قاعدة محلية على هذا الجهاز)
arabic.NetMain=الجهاز الرئيسي (السيرفر): تنزيل وتثبيت SQL Server 2025 Express من مايكروسوفت
arabic.NetBranch=جهاز فرعي: الاتصال بالجهاز الرئيسي برمز الربط
arabic.NetIcon=إعداد الشبكة
arabic.DeleteData=هل تريد أيضاً حذف بيانات البرنامج نهائياً (قاعدة البيانات والنسخ والإعدادات)؟%n%nاختر «لا» للإبقاء على البيانات لتكمل من حيث توقفت عند إعادة التثبيت.
#else
english.TaskDesktop=Create a Desktop icon
english.TaskUninstallIcon=Create an "Uninstall" icon on the Desktop
english.RunNow=Run AUREX_HR_PRO now
english.DeleteData=Do you also want to permanently delete the program data (database, backups, settings)?%n%nChoose No to keep the data so a later reinstall continues where you stopped.
english.NetGroup=Network role of this computer:
english.NetSingle=Standalone computer (local database)
english.NetMain=MAIN computer (server): download and install SQL Server 2025 Express from Microsoft
english.NetBranch=BRANCH computer: connect to the main server with a link code
english.NetIcon=Network setup
#endif

[Tasks]
Name: "desktopicon"; Description: "{cm:TaskDesktop}"; GroupDescription: "{cm:AdditionalIcons}"
Name: "uninstallicon"; Description: "{cm:TaskUninstallIcon}"; GroupDescription: "{cm:AdditionalIcons}"
Name: "netsingle"; Description: "{cm:NetSingle}"; GroupDescription: "{cm:NetGroup}"; Flags: exclusive
Name: "netmain"; Description: "{cm:NetMain}"; GroupDescription: "{cm:NetGroup}"; Flags: exclusive unchecked
Name: "netbranch"; Description: "{cm:NetBranch}"; GroupDescription: "{cm:NetGroup}"; Flags: exclusive unchecked

[Files]
#ifdef LEGACY
Source: "dist_legacy\AUREX_HR_PRO.exe"; DestDir: "{app}"; Flags: ignoreversion
#else
Source: "dist\AUREX_HR_PRO.exe"; DestDir: "{app}"; Flags: ignoreversion
#endif
Source: "assets\oz_uninstall.ico"; DestDir: "{app}"; Flags: ignoreversion
; 100.24.1: تطبيقا الموظف والمدير داخل البرنامج — يُنشران للجوالات تلقائياً عند تشغيل خادم الجوال
Source: "assets\apk\*.apk"; DestDir: "{app}\apk"; Flags: ignoreversion
Source: "assets\oz_network.ico"; DestDir: "{app}"; Flags: ignoreversion

[Icons]
Name: "{autoprograms}\{#AppName}"; Filename: "{app}\AUREX_HR_PRO.exe"
Name: "{autoprograms}\إزالة {#AppName}"; Filename: "{uninstallexe}"; IconFilename: "{app}\oz_uninstall.ico"
Name: "{autodesktop}\{#AppName}"; Filename: "{app}\AUREX_HR_PRO.exe"; Tasks: desktopicon
; أيقونة «إعداد الشبكة»: تفتح البرنامج مباشرة على صفحة الشبكة والسيرفر
Name: "{autoprograms}\{cm:NetIcon} - {#AppName}"; Filename: "{app}\AUREX_HR_PRO.exe"; Parameters: "--netsetup=page"; IconFilename: "{app}\oz_network.ico"
Name: "{autodesktop}\{cm:NetIcon} - {#AppName}"; Filename: "{app}\AUREX_HR_PRO.exe"; Parameters: "--netsetup=page"; IconFilename: "{app}\oz_network.ico"; Tasks: desktopicon
Name: "{autodesktop}\إزالة {#AppName}"; Filename: "{uninstallexe}"; IconFilename: "{app}\oz_uninstall.ico"; Tasks: uninstallicon

[InstallDelete]
Type: files; Name: "{app}\apk\*.apk"
Type: files; Name: "{userdesktop}\ZKAttendancePro4.exe"
Type: files; Name: "{commondesktop}\ZKAttendancePro4.exe"

[Run]
Filename: "{sys}\netsh.exe"; Parameters: "advfirewall firewall delete rule name=""AUREX HR PRO Mobile"""; Flags: runhidden
Filename: "{sys}\netsh.exe"; Parameters: "advfirewall firewall add rule name=""AUREX HR PRO Mobile"" dir=in action=allow program=""{app}\AUREX_HR_PRO.exe"" protocol=TCP profile=private enable=yes"; Flags: runhidden
Filename: "{sys}\netsh.exe"; Parameters: "advfirewall firewall delete rule name=""AUREX HR PRO Discovery"""; Flags: runhidden
Filename: "{sys}\netsh.exe"; Parameters: "advfirewall firewall add rule name=""AUREX HR PRO Discovery"" dir=in action=allow program=""{app}\AUREX_HR_PRO.exe"" protocol=UDP localport=47431 profile=private,domain enable=yes"; Flags: runhidden
Filename: "{app}\AUREX_HR_PRO.exe"; Description: "{cm:RunNow}"; Flags: nowait postinstall skipifsilent shellexec; Tasks: netsingle
Filename: "{app}\AUREX_HR_PRO.exe"; Parameters: "--netsetup=main"; Description: "{cm:NetMain}"; Flags: nowait postinstall skipifsilent shellexec; Tasks: netmain
Filename: "{app}\AUREX_HR_PRO.exe"; Parameters: "--netsetup=branch"; Description: "{cm:NetBranch}"; Flags: nowait postinstall skipifsilent shellexec; Tasks: netbranch
; التحديث من داخل البرنامج تثبيت صامت: أعد فتح البرنامج (يعمل كمسؤول من 100.25.0)
Filename: "{app}\AUREX_HR_PRO.exe"; Flags: nowait shellexec; Check: WizardSilent

[UninstallRun]
Filename: "{sys}\netsh.exe"; Parameters: "advfirewall firewall delete rule name=""AUREX HR PRO Mobile"""; Flags: runhidden; RunOnceId: "DelFwMobile"
Filename: "{sys}\netsh.exe"; Parameters: "advfirewall firewall delete rule name=""AUREX HR PRO Discovery"""; Flags: runhidden; RunOnceId: "DelFwDisc"
; SQL Server نفسه لا يُزال مع البرنامج (فيه بيانات الشركة) — يُزال يدوياً من «إضافة/إزالة البرامج» إن لزم

[Code]
{ 100.31.0: نافذة المثبّت بزوايا دائرية واسعة لتطابق الهوية الملكية (الصور كحلي وذهب) }
function CreateRoundRectRgn(X1, Y1, X2, Y2, W, H: Integer): LongWord; external 'CreateRoundRectRgn@gdi32.dll stdcall';
function SetWindowRgn(hWnd: HWND; hRgn: LongWord; bRedraw: BOOL): Integer; external 'SetWindowRgn@user32.dll stdcall';

procedure InitializeWizard();
begin
  SetWindowRgn(WizardForm.Handle, CreateRoundRectRgn(0, 0, WizardForm.Width + 1, WizardForm.Height + 1, 56, 56), True);
end;

const
  AppKey = 'Software\Microsoft\Windows\CurrentVersion\Uninstall\{C4A8E7D2-61B5-4F93-8E0A-5D3B7C192F84}_is1';

procedure KillApp();
var R: Integer;
begin
  Exec(ExpandConstant('{sys}\taskkill.exe'), '/f /im ZKAttendancePro4.exe', '', SW_HIDE, ewWaitUntilTerminated, R);
  Exec(ExpandConstant('{sys}\taskkill.exe'), '/f /im AUREX_HR_PRO.exe', '', SW_HIDE, ewWaitUntilTerminated, R);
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
  DeleteFile(ExpandConstant('{userdesktop}\ZKAttendancePro4.exe'));
  DeleteFile(ExpandConstant('{commondesktop}\ZKAttendancePro4.exe'));
  DeleteFile(ExpandConstant('{autopf}\ZKAttendance\ZKAttendancePro4.exe'));
  DeleteFile(ExpandConstant('{autopf}\ZKAttendancePro\ZKAttendancePro4.exe'));
  if Found and (not WizardSilent) then
    Log('Previous version removed (data kept).');
end;

function InitializeSetup(): Boolean;
#ifndef LEGACY
var V: TWindowsVersion;
#endif
begin
  Result := True;
#ifndef LEGACY
  { 100.15.1: النسخة الحديثة تحتاج Windows 10 1809 / Server 2019 فما فوق؛ الأقدم (مثل Server 2016) لها مثبّت خاص }
  GetWindowsVersionEx(V);
  if V.Build < 17763 then
  begin
    MsgBox('هذا الجهاز يعمل على Windows Server 2016 أو Windows 10 قديم (بناء ' + IntToStr(V.Build) + ').' + #13#10 +
           'استعمل المثبّت الخاص به: AUREX_HR_PRO_Setup_{#AppVer}_Server2016.exe' + #13#10 +
           'وبعدها التحديثات تختار النسخة المناسبة لهذا الجهاز تلقائياً.', mbInformation, MB_OK);
    Result := False;
  end;
#endif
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
  { إزالة يدوية = يُحذف ترخيص هذا الجهاز؛ الكود المستهلك يبقى مسجلاً فيطلب التثبيت القادم كوداً جديداً.
    الترقية تتم بإزالة صامتة (/VERYSILENT) فلا يُحذف الترخيص عند التحديث. }
  if (CurUninstallStep = usUninstall) and (not UninstallSilent()) then
  begin
    DeleteFile(ExpandConstant('{userappdata}\ZKAttendancePro4\license.dat'));
    { 100.15.2: إيقاف تشغيل السيرفر مع ويندوز (bgmode.RUN_NAME) — وإلا يبقى أمر تشغيل لملف محذوف.
      الإزالة الصامتة (الترقية) تبقيه لأن البرنامج الجديد يستعمل نفس الأمر. }
    RegDeleteValue(HKEY_CURRENT_USER, 'Software\Microsoft\Windows\CurrentVersion\Run', 'AUREX HR PRO Server');
  end;
  if CurUninstallStep = usPostUninstall then
  begin
    if (not UninstallSilent()) and
       (MsgBox(ExpandConstant('{cm:DeleteData}'), mbConfirmation, MB_YESNO or MB_DEFBUTTON2) = IDYES) then
    begin
      DelTree(ExpandConstant('{userappdata}\ZKAttendancePro4'), True, True, True);
          end;
  end;
end;
