<#
.SYNOPSIS
    Automated Silent Setup & Firewall Provisioner for VisionDesk
    Developer: M Designs (https://mdesignsrmd.com/)
#>

Param(
    [switch]$InstallStudentStartup = $true
)

$ErrorActionPreference = "Stop"

Write-Host "==============================================" -ForegroundColor Cyan
Write-Host " VisionDesk Windows Installer & Firewall Setup" -ForegroundColor Cyan
Write-Host " Developer: M Designs (https://mdesignsrmd.com/)" -ForegroundColor Cyan
Write-Host "==============================================" -ForegroundColor Cyan

$InstallDir = "$env:ProgramFiles\VisionDesk"

# 1. Create Target Directory
if (!(Test-Path $InstallDir)) {
    New-Item -ItemType Directory -Path $InstallDir -Force | Out-Null
    Write-Host "[+] Created installation directory: $InstallDir" -ForegroundColor Green
}

# 2. Copy Executables and Assets
$ScriptDir = Split-Path -Parent $MyInvocation.MyCommand.Definition
$DistDir = Join-Path (Split-Path -Parent $ScriptDir) "dist"
$AssetsDir = Join-Path (Split-Path -Parent $ScriptDir) "assets"

if (Test-Path "$DistDir\VisionDeskTeacher.exe") {
    Copy-Item "$DistDir\VisionDeskTeacher.exe" -Destination $InstallDir -Force
    Write-Host "[+] Installed VisionDeskTeacher.exe" -ForegroundColor Green
}

if (Test-Path "$DistDir\VisionDeskStudent.exe") {
    Copy-Item "$DistDir\VisionDeskStudent.exe" -Destination $InstallDir -Force
    Write-Host "[+] Installed VisionDeskStudent.exe" -ForegroundColor Green
}

if (Test-Path $AssetsDir) {
    Copy-Item $AssetsDir -Destination $InstallDir -Recurse -Force
    Write-Host "[+] Copied Assets directory" -ForegroundColor Green
}

# 3. Configure Windows Firewall Rules
Write-Host "[*] Configuring Windows Firewall rules for TCP (8888) and UDP (9999)..." -ForegroundColor Yellow
try {
    netsh advfirewall firewall delete rule name="VisionDesk Teacher TCP Server" 2>$null | Out-Null
    netsh advfirewall firewall delete rule name="VisionDesk Discovery UDP" 2>$null | Out-Null

    netsh advfirewall firewall add rule name="VisionDesk Teacher TCP Server" dir=in action=allow protocol=TCP localport=8888 profile=any | Out-Null
    netsh advfirewall firewall add rule name="VisionDesk Discovery UDP" dir=in action=allow protocol=UDP localport=9999 profile=any | Out-Null
    Write-Host "[+] Firewall rules configured successfully!" -ForegroundColor Green
} catch {
    Write-Host "[!] Warning: Firewall rule creation failed. Run PowerShell as Administrator." -ForegroundColor Red
}

# 4. Configure Student Windows Startup Entry
if ($InstallStudentStartup) {
    $StudentPath = "$InstallDir\VisionDeskStudent.exe"
    $RegKey = "HKCU:\Software\Microsoft\Windows\CurrentVersion\Run"
    Set-ItemProperty -Path $RegKey -Name "VisionDeskStudent" -Value "`"$StudentPath`""
    Write-Host "[+] Added VisionDesk Student Agent to Windows Startup (Registry)" -ForegroundColor Green
}

Write-Host "`n==============================================" -ForegroundColor Cyan
Write-Host " INSTALLATION COMPLETED SUCCESSFULLY!" -ForegroundColor Cyan
Write-Host " Target Directory: $InstallDir" -ForegroundColor Cyan
Write-Host "==============================================" -ForegroundColor Cyan
