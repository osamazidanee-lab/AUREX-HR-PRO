@echo off
setlocal enabledelayedexpansion
title Remove old ZK Attendance version
echo ============================================================
echo   Remove the OLD ZK Attendance program (any version)
echo ============================================================
echo.
echo   [1] Remove the program only            (your data is KEPT)
echo   [2] Remove the program AND the data    (a backup copy goes to your Desktop first)
echo   [3] Cancel
echo.
set /p C=Choose 1, 2 or 3 and press Enter: 
if "%C%"=="3" exit /b 0
if not "%C%"=="1" if not "%C%"=="2" exit /b 0

for /f "usebackq delims=" %%D in (`powershell -NoProfile -Command "[Environment]::GetFolderPath('Desktop')"`) do set "DESK=%%D"
echo.
echo Closing the program ...
taskkill /f /im ZKAttendance.exe >nul 2>&1

echo Removing program files and icons ...
del /f /q "%DESK%\ZKAttendance.exe" >nul 2>&1
del /f /q "%DESK%\ZK Attendance Pro.lnk" >nul 2>&1
del /f /q "%DESK%\Uninstall ZK Attendance Pro.lnk" >nul 2>&1
if exist "%LOCALAPPDATA%\Programs\ZKAttendancePro" rmdir /s /q "%LOCALAPPDATA%\Programs\ZKAttendancePro"
netsh advfirewall firewall delete rule name="ZKAttendance block inbound" >nul 2>&1
reg delete "HKCU\Software\Microsoft\Windows\CurrentVersion\Uninstall\ZKAttendancePro" /f >nul 2>&1

REM If the Setup-installed version exists, use its own uninstaller too
for %%P in ("%ProgramFiles%\ZKAttendancePro\unins000.exe" "%ProgramFiles(x86)%\ZKAttendancePro\unins000.exe") do (
  if exist %%P (echo Running the installed uninstaller ... & start /wait "" %%P /SILENT /SUPPRESSMSGBOXES)
)

if "%C%"=="2" (
  echo.
  echo WARNING: this deletes the database permanently.
  set /p OK=Type DELETE to confirm: 
  if /i "!OK!"=="DELETE" (
    for /f "usebackq delims=" %%T in (`powershell -NoProfile -Command "Get-Date -Format yyyyMMdd_HHmm"`) do set "TS=%%T"
    set "BK=%DESK%\ZKAttendance_data_backup_!TS!"
    mkdir "!BK!" >nul 2>&1
    for %%F in ("%APPDATA%\ZKAttendancePro" "%APPDATA%\ZKAttendancePro3") do (
      if exist %%F (
        xcopy %%F "!BK!\%%~nxF\" /E /I /Y /Q >nul
        rmdir /s /q %%F
        echo Deleted %%F  - backup copy: !BK!\%%~nxF
      )
    )
  ) else (
    echo Not confirmed - data kept.
  )
)
echo.
echo Done. The old program was removed.
pause
