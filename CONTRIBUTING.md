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
   mypy slimewrist main.py
   ```
5. Опишите в pull request, что поменялось и как вы это проверили. Для интерфейса — приложите снимок
   (`python main.py --shots build/shots` сохраняет снимки окна).

Пишите код так, чтобы его было легко читать: короткие функции, понятные имена, комментарии там,
где решение неочевидно. Тексты интерфейса пишутся по-русски через `tr()` и переводятся во все
9 языков (`slimewrist/assets/i18n/*.json`, проверка — `python tools/i18n_check.py`);
сообщения коммитов — на английском.

## Выпуск версии

Приложение собирает и публикует GitHub на своей машине с Windows
(`.github/workflows/release.yml`), поэтому с домашнего компьютера ничего большого не загружается.

1. Поднимите `__version__` в `slimewrist/__init__.py` по SemVer (исправления — 2.0.1, новые возможности —
   2.1.0, большие изменения — 3.0.0), добавьте запись в `CHANGELOG.md`
   и отправьте изменения на GitHub.
2. Запустите сборку одним из способов:
   - `выпустить версию.bat` (в первый раз предложит установить GitHub CLI и войти в GitHub);
   - на GitHub: Actions → release → Run workflow;
   - отправьте метку `vX.Y.Z`.
3. Через 5–10 минут в Releases появится выпуск с `SlimeWrist-Setup.exe` и `SlimeWrist-portable.zip`.
   Сборка сначала прогоняет тесты и не публикует выпуск, если они не прошли.

Установленные копии увидят новую версию и предложат обновиться — сами они ничего не ставят.
