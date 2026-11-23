@echo off
powershell.exe -NoProfile -ExecutionPolicy Bypass -File "%~dp0build\review-ai-redesign.ps1" -Action Revert
pause
