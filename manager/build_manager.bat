@echo off
setlocal
cd /d "%~dp0"
title Build AUREX HR PRO License Manager
echo ==============================================================
echo  Building AUREX HR PRO License Manager  (Windows 10 / 11 / Server)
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
echo (tick "Add python.exe to PATH"), then run build_manager.bat again.
pause
exit /b 1

:havepy
echo Using Python: %PY%
taskkill /f /im ZKLicenseManager.exe >nul 2>&1
taskkill /f /im AUREX_HR_PRO_License_Manager.exe >nul 2>&1
%PY% -m pip install -r requirements.txt
if errorlevel 1 goto fail

echo.
echo [1/3] Building AUREX HR PRO License Manager ...
%PY% -m PyInstaller --noconfirm --clean --onefile --noconsole --name AUREX_HR_PRO_License_Manager --icon assets\manager.ico --add-data "assets\manager.ico;assets" --distpath dist_manager --workpath build_manager run_manager.py
if errorlevel 1 goto fail
if not exist "dist_manager\AUREX_HR_PRO_License_Manager.exe" goto fail

echo.
echo [2/3] Self-test of the built manager ...
if exist "%TEMP%\zkm_selftest.txt" del "%TEMP%\zkm_selftest.txt"
start /wait "" "dist_manager\AUREX_HR_PRO_License_Manager.exe" --selftest "%TEMP%\zkm_selftest.txt"
findstr /c:"SELFTEST_OK" "%TEMP%\zkm_selftest.txt" >nul 2>&1
if errorlevel 1 goto selftestfail

echo.
echo [3/3] Creating the installer (Next - Next - Finish wizard) ...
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
"%ISCC%" manager_installer.iss
if errorlevel 1 goto fail
set "DESK=%USERPROFILE%\Desktop"
for /f "usebackq delims=" %%D in (`powershell -NoProfile -Command "[Environment]::GetFolderPath('Desktop')"`) do set "DESK=%%D"
copy /y "installer_output\AUREX_HR_PRO_License_Manager_Setup_6.0.0.exe" "%DESK%\AUREX_HR_PRO_License_Manager_Setup_6.0.0.exe" >nul
echo.
echo ==============================================================
echo  DONE.  AUREX_HR_PRO_License_Manager_Setup_6.0.0.exe is on your Desktop.
echo  KEEP IT FOR YOURSELF ONLY - do not give it to customers.
echo  Install it: Next - Next - Install - Finish, then create your
echo  owner password. Your keys: %%APPDATA%%\ZKLicenseManager
echo ==============================================================
if /i not "%~1"=="auto" start "" "%DESK%\AUREX_HR_PRO_License_Manager_Setup_6.0.0.exe"
goto end

:noiscc
echo.
echo Could not install Inno Setup automatically. Install it from https://jrsoftware.org/isdl.php then run build_manager.bat again.
goto end

:selftestfail
echo.
echo SELF-TEST FAILED. Details:
if exist "%TEMP%\zkm_selftest.txt" type "%TEMP%\zkm_selftest.txt"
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
