@echo off
chcp 65001 >nul
cd /d "%~dp0"
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0tools\build_release.ps1"
if errorlevel 1 (
  echo.
  echo Сборка завершилась с ошибкой. Подробности выше.
  pause
  exit /b 1
)
echo.
echo Готово. Результаты находятся в папке release.
pause
