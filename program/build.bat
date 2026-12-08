@echo off
setlocal
cd /d "%~dp0"
title Build ZK Attendance Pro v3.1
echo ==============================================================
echo  Building ZK Attendance Pro v3.1  (Windows 10 / 11 / Server)
echo  Please wait 3-6 minutes. Do NOT close this window.
echo ==============================================================
set "PY="
call :findpy
if defined PY goto havepy

echo Python 3.11+ not found. Installing Python 3.11 ...
where winget >nul 2>&1
if not errorlevel 1 winget install -e --id Python.Python.3.11 --silent --accept-package-agreements --accept-source-agreements
call :findpy
if defined PY goto havepy

echo Downloading Python from python.org ...
powershell -NoProfile -ExecutionPolicy Bypass -Command "[Net.ServicePointManager]::SecurityProtocol=[Net.SecurityProtocolType]::Tls12; Invoke-WebRequest -UseBasicParsing 'https://www.python.org/ftp/python/3.11.9/python-3.11.9-amd64.exe' -OutFile '%TEMP%\py311.exe'"
if exist "%TEMP%\py311.exe" "%TEMP%\py311.exe" /quiet InstallAllUsers=0 PrependPath=1 Include_launcher=1 Include_test=0
call :findpy
if defined PY goto havepy

echo.
echo FAILED: could not install Python automatically.
echo Install Python 3.11 or newer from https://www.python.org/downloads/
echo (tick "Add python.exe to PATH"), then run build.bat again.
pause
exit /b 1

:havepy
echo Using Python: %PY%
taskkill /f /im ZKAttendance.exe >nul 2>&1
%PY% -m pip install -r requirements.txt
if errorlevel 1 goto fail

echo.
echo [1/4] Embedding your public licence key (from ZK License Manager) ...
%PY% tools\prepare_pub.py
if not errorlevel 1 goto keyok
echo.
echo ==============================================================
echo  FIRST TIME ONLY: the License Manager window opens now.
echo  Choose your OWNER PASSWORD (10+ characters) and write it down.
echo  Then CLOSE that window - the build continues by itself.
echo ==============================================================
%PY% run_manager.py
%PY% tools\prepare_pub.py
if errorlevel 1 goto fail
:keyok
if exist dist rmdir /s /q dist
if exist build rmdir /s /q build
if exist installer_output rmdir /s /q installer_output

echo.
echo [2/4] Building the program ...
%PY% -m PyInstaller --noconfirm --clean --onefile --noconsole --name ZKAttendance --icon assets\logo.ico --collect-data arabic_reshaper --hidden-import bidi run.py
if errorlevel 1 goto fail
if not exist "dist\ZKAttendance.exe" goto fail

echo.
echo [3/4] Self-test of the built program ...
set "ZK_DATA_DIR=%TEMP%\zk_selftest_data"
if exist "%TEMP%\zk_selftest.txt" del "%TEMP%\zk_selftest.txt"
start /wait "" "dist\ZKAttendance.exe" --selftest "%TEMP%\zk_selftest.txt"
set "ZK_DATA_DIR="
findstr /c:"SELFTEST_OK" "%TEMP%\zk_selftest.txt" >nul 2>&1
if errorlevel 1 goto selftestfail
rmdir /s /q "%TEMP%\zk_selftest_data" >nul 2>&1

echo.
echo [4/4] Creating the installer (Next - Next - Finish wizard) ...
set "ISCC="
call :findiscc
if defined ISCC goto haveiscc
echo Inno Setup not found. Installing it ...
where winget >nul 2>&1
if not errorlevel 1 winget install -e --id JRSoftware.InnoSetup --silent --accept-package-agreements --accept-source-agreements
call :findiscc
if defined ISCC goto haveiscc
powershell -NoProfile -ExecutionPolicy Bypass -Command "[Net.ServicePointManager]::SecurityProtocol=[Net.SecurityProtocolType]::Tls12; Invoke-WebRequest -UseBasicParsing 'https://jrsoftware.org/download.php/is.exe' -OutFile '%TEMP%\innosetup.exe'"
if exist "%TEMP%\innosetup.exe" "%TEMP%\innosetup.exe" /VERYSILENT /SUPPRESSMSGBOXES /NORESTART /CURRENTUSER
call :findiscc
if not defined ISCC goto noiscc
:haveiscc
"%ISCC%" installer.iss
if errorlevel 1 goto fail
set "DESK=%USERPROFILE%\Desktop"
for /f "usebackq delims=" %%D in (`powershell -NoProfile -Command "[Environment]::GetFolderPath('Desktop')"`) do set "DESK=%%D"
copy /y "installer_output\ZKAttendance_Setup_3.1.0.exe" "%DESK%\ZKAttendance_Setup_3.1.0.exe" >nul
echo.
echo ==============================================================
echo  DONE.  ZKAttendance_Setup_3.1.0.exe is on your Desktop.
echo  Double-click it: Next - Next - Install - Finish.
echo  It installs the program like any other program (Start menu,
echo  Desktop icon, Apps and Features / Uninstall).
echo  Install it on any computer; each computer needs its own codes
echo  (made for you in ZK License Manager).
echo  Data folder: %%APPDATA%%\ZKAttendancePro3
echo ==============================================================
if /i not "%~1"=="auto" start "" "%DESK%\ZKAttendance_Setup_3.1.0.exe"
goto end

:noiscc
echo.
echo Could not install Inno Setup automatically. Install it from https://jrsoftware.org/isdl.php then run build.bat again.
goto end

:selftestfail
echo.
echo SELF-TEST FAILED. Details:
if exist "%TEMP%\zk_selftest.txt" type "%TEMP%\zk_selftest.txt"
:fail
echo.
echo BUILD FAILED. Take a screenshot of this window and send it.
if /i "%~1"=="auto" exit /b 1
:end
if /i not "%~1"=="auto" pause
exit /b 0

:findiscc
set "ISCC="
for %%P in ("%ProgramFiles(x86)%\\Inno Setup 6\\ISCC.exe" "%ProgramFiles%\\Inno Setup 6\\ISCC.exe" "%LocalAppData%\\Programs\\Inno Setup 6\\ISCC.exe") do if exist %%P set "ISCC=%%~P"
goto :eof

:findpy
set "PY="
for %%V in (3.13 3.12 3.11) do (
  if not defined PY (
    py -%%V -c "import sys" >nul 2>&1
    if not errorlevel 1 set "PY=py -%%V"
  )
)
if defined PY goto :eof
python -c "import sys;sys.exit(0 if sys.version_info>=(3,11) else 1)" >nul 2>&1
if not errorlevel 1 set "PY=python"
if defined PY goto :eof
if exist "%LocalAppData%\Programs\Python\Python311\python.exe" set PY="%LocalAppData%\Programs\Python\Python311\python.exe"
if defined PY goto :eof
if exist "%ProgramFiles%\Python311\python.exe" set PY="%ProgramFiles%\Python311\python.exe"
goto :eof
