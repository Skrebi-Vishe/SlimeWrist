@echo off
chcp 65001 >nul
cd /d "%~dp0"
python main.py --shots build\shots
echo.
echo Готово: снимки окна в папке build\shots
pause
