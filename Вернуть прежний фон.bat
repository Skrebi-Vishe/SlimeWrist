@echo off
chcp 65001 >nul
powershell.exe -NoProfile -ExecutionPolicy Bypass -File "%~dp0tools\rollback_release.ps1" -BackupPointer "build\last-live-ambient-backup.json"
pause
