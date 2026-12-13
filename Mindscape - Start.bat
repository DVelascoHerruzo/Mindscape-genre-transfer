@echo off
rem Starts the Mindscape app and opens it at http://localhost:8000/. Close this window to stop it. See app\README.md.
title Mindscape
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0app\start.ps1" %*
if errorlevel 1 pause
