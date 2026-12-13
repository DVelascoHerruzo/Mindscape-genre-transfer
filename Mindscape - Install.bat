@echo off
rem Installs the Mindscape app (the real models on this computer's NVIDIA GPU). Run it once. See app\README.md.
title Mindscape - Install
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0app\install.ps1" %*
echo.
pause
