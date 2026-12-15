@echo off
chcp 65001 >nul
cd /d "%~dp0"
rem Снимки окна на ПК на каждом языке, в папке build\shots-lang
for %%L in (en de es fr ja pl pt-BR uk zh-Hans) do (
  echo %%L
  python main.py --shots build\shots-lang\%%L --lang %%L > nul
)
echo.
echo Готово: снимки в папке build\shots-lang
pause
