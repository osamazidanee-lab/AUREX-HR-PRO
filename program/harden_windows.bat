@echo off
net session >nul 2>&1
if errorlevel 1 (
  echo Run this file as Administrator: right-click, Run as administrator.
  pause
  exit /b 1
)
set /p EXE=Full path of ZKAttendance.exe (example C:\ZK\ZKAttendance.exe): 
if not exist "%EXE%" (
  echo File not found.
  pause
  exit /b 1
)
netsh advfirewall firewall delete rule name="ZKAttendance block inbound" >nul 2>&1
netsh advfirewall firewall add rule name="ZKAttendance block inbound" dir=in action=block program="%EXE%" enable=yes profile=any
echo Done. No other computer on the network can connect to the program.
echo (The program already listens on 127.0.0.1 only; this is a second layer.)
echo The program can still reach the fingerprint devices (outbound).
pause
