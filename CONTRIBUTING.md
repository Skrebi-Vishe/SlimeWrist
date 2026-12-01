# Участие в разработке

Спасибо, что хотите помочь SlimeWrist!

## Ошибки и идеи

- Ошибку опишите через [шаблон «Ошибка»](https://github.com/Skrebi-Vishe/SlimeWrist/issues/new?template=bug_report.yml)
  и приложите `slimewrist.log` из папки программы.
- Идею — через [шаблон «Идея»](https://github.com/Skrebi-Vishe/SlimeWrist/issues/new?template=feature_request.yml).

## Изменения в коде

1. Сделайте fork и отдельную ветку.
2. Установите зависимости: `pip install -r requirements.txt`.
3. Проверьте без шлема: `python main.py --demo` (демо-данные) или `python main.py --panel` (панель в окне).
4. Перед pull request:
   ```
   python -m unittest discover -s tests
   ruff check .
   ruff format --check .
   ```
5. Опишите в pull request, что поменялось и как вы это проверили. Для интерфейса — приложите снимок
   (`python main.py --shots build/shots` сохраняет снимки окна).

Пишите код так, чтобы его было легко читать: короткие функции, понятные имена, комментарии там,
где решение неочевидно. Тексты интерфейса — на русском, сообщения коммитов — на английском.

## Выпуск версии

1. Поднимите `__version__` в `slimewrist/__init__.py` и добавьте запись в `CHANGELOG.md`.
2. Запустите `выпустить версию.bat`. Он соберёт приложение и создаст на GitHub выпуск `vX.Y.Z`
   с `SlimeWrist-portable.zip` и описанием из `CHANGELOG.md`. В первый раз он предложит установить
   GitHub CLI и войти в GitHub через браузер.

Установленные копии увидят новую версию и предложат обновиться — сами они ничего не ставят.
