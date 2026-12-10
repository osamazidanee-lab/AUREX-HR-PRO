@echo off
setlocal
cd /d "%~dp0program"
title Build AUREX HR PRO 10.2.1
set "PY="
for %%V in (3.12 3.11) do if not defined PY py -%%V -c "import sys" >nul 2>&1 && set "PY=py -%%V"
if not defined PY (
  echo Python 3.11 or 3.12 is required.
  echo Install it from https://www.python.org/downloads/ then run this file again.
  goto fail
)
%PY% -m venv "%TEMP%\aurex_build" || goto fail
set "VPY=%TEMP%\aurex_build\Scripts\python.exe"
"%VPY%" -m pip install PySide6 pyodbc cryptography pyzk requests openpyxl pyinstaller qrcode pillow || goto fail
"%VPY%" tools\prepare_pub.py || goto fail
"%VPY%" -m PyInstaller --noconfirm --clean --onefile --noconsole --name AUREX_HR_PRO --icon assets\oz_logo.ico --add-data "zkdesk\assets\help;zkdesk\assets\help" --add-data "zkdesk\assets\fonts;zkdesk\assets\fonts" --hidden-import pyodbc --hidden-import zk --hidden-import requests --hidden-import openpyxl --hidden-import PIL --hidden-import qrcode run_desktop.py || goto fail
set "ISCC="
for %%P in ("%ProgramFiles(x86)%\Inno Setup 6\ISCC.exe" "%ProgramFiles%\Inno Setup 6\ISCC.exe" "%LocalAppData%\Programs\Inno Setup 6\ISCC.exe") do if exist %%P set "ISCC=%%~P"
if not defined ISCC (
  echo The program is ready: program\dist\AUREX_HR_PRO.exe
  echo For the installer, install Inno Setup 6 from https://jrsoftware.org/isdl.php and run this file again.
  pause
  exit /b 0
)
"%ISCC%" installer_desktop.iss || goto fail
echo DONE: program\installer_output\AUREX_HR_PRO_Setup_10.2.1.exe
explorer installer_output
pause
exit /b 0
:fail
echo BUILD FAILED. Take a screenshot of this window and send it.
pause
exit /b 1
