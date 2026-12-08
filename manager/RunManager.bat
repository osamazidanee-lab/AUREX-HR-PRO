@echo off
setlocal
cd /d "%~dp0"
title AUREX HR PRO License Manager
set "PY="
for %%V in (3.13 3.12 3.11) do (
  if not defined PY (
    py -%%V -c "import sys" >nul 2>&1
    if not errorlevel 1 set "PY=py -%%V"
  )
)
if not defined PY python -c "import sys;sys.exit(0 if sys.version_info>=(3,11) else 1)" >nul 2>&1 && set "PY=python"
if not defined PY (
  echo Python 3.11+ is required. Run build_manager.bat (it installs Python) or install it from python.org.
  pause
  exit /b 1
)
%PY% -m pip install -q flask waitress cryptography
%PY% run_manager.py
