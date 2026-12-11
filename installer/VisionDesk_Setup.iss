#define MyAppName "VisionDesk"
#define MyAppVersion "1.0.0"
#define MyAppPublisher "M Designs"
#define MyAppURL "https://mdesignsrmd.com/"
#define MyAppExeName "VisionDeskTeacher.exe"
#define MyStudentExeName "VisionDeskStudent.exe"

[Setup]
AppId={{5A0897F2-6D3E-4B9F-83C1-90B76F71A310}
AppName={#MyAppName}
AppVersion={#MyAppVersion}
AppPublisher={#MyAppPublisher}
AppPublisherURL={#MyAppURL}
AppSupportURL={#MyAppURL}
AppUpdatesURL={#MyAppURL}
DefaultDirName={autopf}\{#MyAppName}
DefaultGroupName={#MyAppName}
DisableProgramGroupPage=no
OutputDir=..\dist_out
OutputBaseFilename=VisionDesk_Setup
Compression=lzma2/ultra64
SolidCompression=yes
WizardStyle=modern
PrivilegesRequired=admin

[Languages]
Name: "english"; MessagesFile: "compiler:Default.isl"

[Tasks]
Name: "desktopicon"; Description: "{cm:CreateDesktopIcon}"; GroupDescription: "{cm:AdditionalIcons}"
Name: "studentstartup"; Description: "Run VisionDesk Student Agent automatically on Windows Startup (Background Service)"; GroupDescription: "Student Autostart Configuration:"; Flags: checkedonce

[Files]
Source: "..\dist\{#MyAppExeName}"; DestDir: "{app}"; Flags: ignoreversion
Source: "..\dist\{#MyStudentExeName}"; DestDir: "{app}"; Flags: ignoreversion
Source: "..\assets\*"; DestDir: "{app}\assets"; Flags: ignoreversion recursesubdirs createallsubdirs

[Icons]
Name: "{group}\VisionDesk Teacher Console"; Filename: "{app}\{#MyAppExeName}"; Comment: "Teacher Classroom Monitoring & Broadcasting Console"
Name: "{group}\VisionDesk Student Agent"; Filename: "{app}\{#MyStudentExeName}"; Comment: "Student Client Agent"
Name: "{group}\Uninstall VisionDesk"; Filename: "{uninstallexe}"
Name: "{autoprograms}\VisionDesk Teacher Console"; Filename: "{app}\{#MyAppExeName}"
Name: "{autoprograms}\VisionDesk Student Agent"; Filename: "{app}\{#MyStudentExeName}"
Name: "{autodesktop}\VisionDesk Teacher Console"; Filename: "{app}\{#MyAppExeName}"; Tasks: desktopicon
Name: "{autodesktop}\VisionDesk Student Agent"; Filename: "{app}\{#MyStudentExeName}"; Tasks: desktopicon

[Registry]
Root: HKCU; Subkey: "Software\Microsoft\Windows\CurrentVersion\Run"; ValueType: string; ValueName: "VisionDeskStudent"; ValueData: """{app}\{#MyStudentExeName}"""; Tasks: studentstartup; Flags: uninsdeletevalue

[Run]
; Windows Firewall Rules (TCP 8888 for server/streaming, UDP 9999 for auto-discovery)
Filename: "netsh"; Parameters: "advfirewall firewall add rule name=""VisionDesk Teacher TCP Server"" dir=in action=allow protocol=TCP localport=8888 profile=any"; Flags: runhidden; StatusMsg: "Configuring Firewall for TCP Server (Port 8888)..."
Filename: "netsh"; Parameters: "advfirewall firewall add rule name=""VisionDesk Discovery UDP"" dir=in action=allow protocol=UDP localport=9999 profile=any"; Flags: runhidden; StatusMsg: "Configuring Firewall for UDP Discovery (Port 9999)..."

; Optional post-install launches
Filename: "{app}\{#MyAppExeName}"; Description: "Launch {#MyAppName} Teacher Console"; Flags: nowait postinstall skipifsilent
Filename: "{app}\{#MyStudentExeName}"; Description: "Start Student Agent Background Service"; Flags: nowait postinstall skipifsilent

[UninstallRun]
Filename: "netsh"; Parameters: "advfirewall firewall delete rule name=""VisionDesk Teacher TCP Server"""; Flags: runhidden
Filename: "netsh"; Parameters: "advfirewall firewall delete rule name=""VisionDesk Discovery UDP"""; Flags: runhidden

