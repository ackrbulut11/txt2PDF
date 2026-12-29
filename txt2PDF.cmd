@echo off
rem Double-click this file to set up and open txt2PDF.
title txt2PDF
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0src\start.ps1"
if errorlevel 1 pause
