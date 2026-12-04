@echo off
powershell -NoLogo -NoProfile -ExecutionPolicy Bypass -File "%~dp0open-local-dashboard.ps1"
if errorlevel 1 pause
