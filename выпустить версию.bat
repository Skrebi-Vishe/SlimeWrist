@echo off
chcp 65001 >nul
cd /d "%~dp0"
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0tools\publish_release.ps1"
if errorlevel 1 (
  echo.
  echo Выпуск не выполнен. Подробности выше.
  pause
  exit /b 1
)
echo.
echo Новая версия опубликована на GitHub.
pause
