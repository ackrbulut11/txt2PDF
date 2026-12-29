@echo off
rem Double-click this file to start txt2PDF.
title txt2PDF
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0start.ps1" %*
if errorlevel 1 pause
