; ZK Doctor - فحص وصيانة ZK Attendance Pro (Inno Setup 6)
#define AppName "ZK Doctor"
#define AppVer "5.0.5"
#define AppPub "Osama Zidan - IT & Communication Technology"
#define ArabicIsl CompilerPath + "Languages\Arabic.isl"

[Setup]
AppId={{7B1E2C94-3A5D-4E68-9F10-2D8C6A4B5E37}
AppName={#AppName}
AppVersion={#AppVer}
AppPublisher={#AppPub}
DefaultDirName={autopf}\ZKDoctor
DefaultGroupName={#AppName}
DisableProgramGroupPage=yes
UninstallDisplayName={#AppName}
UninstallDisplayIcon={app}\ZKDoctor.exe
SetupIconFile=assets\logo.ico
WizardStyle=modern
WizardImageFile=assets\oz_wizard_large.bmp
WizardSmallImageFile=assets\oz_wizard_small.bmp
OutputDir=installer_output
OutputBaseFilename=ZKDoctor_Setup_{#AppVer}
Compression=lzma2/max
SolidCompression=yes
PrivilegesRequired=admin
ArchitecturesInstallIn64BitMode=x64compatible
CloseApplications=yes
AllowNoIcons=yes

[Languages]
Name: "english"; MessagesFile: "compiler:Default.isl"
#if FileExists(ArabicIsl)
Name: "arabic"; MessagesFile: "{#ArabicIsl}"
#endif

[CustomMessages]
english.TaskDesktop=Create a Desktop icon
english.RunNow=Run ZK Doctor now
arabic.TaskDesktop=إنشاء أيقونة على سطح المكتب
arabic.RunNow=تشغيل ZK Doctor الآن

[Tasks]
Name: "desktopicon"; Description: "{cm:TaskDesktop}"; GroupDescription: "{cm:AdditionalIcons}"

[Files]
Source: "dist\ZKDoctor.exe"; DestDir: "{app}"; Flags: ignoreversion

[Icons]
Name: "{autoprograms}\{#AppName}"; Filename: "{app}\ZKDoctor.exe"
Name: "{autodesktop}\{#AppName}"; Filename: "{app}\ZKDoctor.exe"; Tasks: desktopicon

[Run]
Filename: "{app}\ZKDoctor.exe"; Description: "{cm:RunNow}"; Flags: nowait postinstall skipifsilent
