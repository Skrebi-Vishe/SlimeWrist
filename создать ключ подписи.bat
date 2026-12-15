@echo off
chcp 65001 >nul
cd /d "%~dp0"
echo Создаю ключ подписи выпусков SlimeWrist (один раз)...
python tools\sign_release.py keygen
if errorlevel 1 py tools\sign_release.py keygen
echo.
pause
