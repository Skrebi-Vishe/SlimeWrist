<div align="center">

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/brand/logo-name-dark.png">
  <img src="docs/brand/logo-name-light.png" width="220" alt="SlimeWrist">
</picture>

**Панель трекеров SlimeVR на запястье в SteamVR**<br>
<sub>A SlimeVR tracker panel on your wrist in SteamVR: warm-up, battery, connection and resets without taking off the headset.</sub>

[![Release](https://img.shields.io/github/v/release/Skrebi-Vishe/SlimeWrist?label=%D0%B2%D0%B5%D1%80%D1%81%D0%B8%D1%8F&color=6CC6F0)](https://github.com/Skrebi-Vishe/SlimeWrist/releases/latest)
[![Downloads](https://img.shields.io/github/downloads/Skrebi-Vishe/SlimeWrist/total?label=%D1%81%D0%BA%D0%B0%D1%87%D0%B8%D0%B2%D0%B0%D0%BD%D0%B8%D0%B9)](https://github.com/Skrebi-Vishe/SlimeWrist/releases)
[![License: MIT](https://img.shields.io/badge/license-MIT-green)](LICENSE)
![Windows 10/11](https://img.shields.io/badge/Windows-10%20%7C%2011-0078D4)
![Python 3.10+](https://img.shields.io/badge/Python-3.10%2B-3776AB)

[**Скачать**](https://github.com/Skrebi-Vishe/SlimeWrist/releases/latest) ·
[Что умеет](#что-умеет) ·
[Установка](#установка) ·
[Из исходников](#запуск-из-исходников) ·
[Участие](CONTRIBUTING.md)

</div>

Панель трекеров [SlimeVR](https://slimevr.dev) на запястье в SteamVR — как часы. Видно, какие трекеры
прогрелись, у кого садится заряд, кто потерял связь, и можно сделать сброс, не снимая шлем.
На компьютере открывается окно с тем же состоянием и настройками.

<p>
  <img src="docs/screenshots/vr-panel.png" width="32%" alt="Панель на запястье">
  <img src="docs/screenshots/vr-panel-open.png" width="32%" alt="Все трекеры, шлем и контроллеры">
  <img src="docs/screenshots/vr-settings.png" width="32%" alt="Настройки в VR">
</p>

<!-- Живые записи из шлема (зацикленные GIF), когда будут готовы:
<p>
  <img src="docs/media/open-close.gif" width="49%" alt="Раскрыть и свернуть все трекеры">
  <img src="docs/media/move-resize.gif" width="49%" alt="Перенос панели другим контроллером и уголок размера">
</p>
<p>
  <img src="docs/screenshots/pc-window.png" width="100%" alt="Окно на ПК">
</p>
-->

## Что умеет

- **Прогрев трекеров.** Сначала «не трогать 30 с», затем наблюдение за температурой. Прогрев нужен только
  BMI160 и BMI270 (у них дрейф заметно зависит от температуры): трекер готов, когда температура перестала
  меняться (20 минут, разброс за 5 минут меньше 0,5 °C). LSM6DSV, ICM и другие датчики готовы сразу после
  30 секунд покоя; отсчёт для всех можно включить в настройках.
- **Заряд и связь.** Низкий заряд и потеря связи сразу видны на панели и приходят уведомлением в поле зрения.
  Для каждого трекера — прогноз «хватит ещё …» по скорости разряда. При запуске — напоминание, какие трекеры
  стоит зарядить перед игрой.
- **Шлем и контроллеры** из SteamVR: заряд с прогнозом и уведомления на 20 и 10 %. В окне на ПК они
  всегда видны в левой колонке; нажатие открывает карточку с графиком заряда за сеанс.
- **Сбросы из VR.** Полный сброс, сброс поворота, крепление тела (Body) и ступней (Feet), пауза трекинга.
  По желанию — напоминание, если давно не было сброса.
- **Сеанс:** напоминание о перерыве (своё время), итог сеанса (что зарядить, какие трекеры теряли связь),
  история уведомлений, режим сна (**бета**: тусклая панель и пауза трекинга, выход — «Проснуться»).
- **Трекеры Vive, Tundra, PICO Motion** — комплектом из SteamVR. Пока **бета**: проверить на настоящих
  трекерах не на чем, может работать неточно.
- **Плавные анимации, как в макете,** и экономия: если SteamVR пропускает кадры, панель сама отключает
  анимации, чтобы не мешать игре.
- **Панель там, где удобно.** Левая или правая рука, «как часы» или на ладони, размер и сдвиг;
  можно просто взять панель другим контроллером и переставить, а за уголок снаружи — поменять ширину
  и высоту. У каждой руки может быть своё место. Панель держит нижний край и раскрывается вверх.
- **Кнопки внизу панели:** «Все трекеры» / «← Назад», обновить, замок, свернуть и настройки всегда
  в одной строке под лучом — они не уезжают, когда панель меняет размер.
- **Уведомления в поле зрения:** одно из шести мест, размер и точный сдвиг выше/ниже, влево/вправо.
- **Когда показывать:** при повороте запястья к лицу, всегда или по кнопке контроллера; панель можно
  свернуть в маленькую плашку.
- **Блокировка** от случайных нажатий.
- **10 языков:** русский, English, Deutsch, Español, Français, 日本語, Polski, Português (Brasil),
  Українська, 简体中文 — выбор в окне на ПК и прямо в VR.
- **Окно на ПК** — обзор трекеров, все настройки и справка из гайда. Сворачивается в трей, как SlimeVR.
- **Обновления по кнопке.** Когда выходит новая версия, в окне ПК появляется уведомление.
  Обновляется только если нажать «Обновить»; настройки и журнал сохраняются. Проверку можно выключить в настройках.

Работает поверх любой игры в SteamVR (например, VRChat) и вместе с OVR Toolkit. Через Virtual Desktop
тоже; если панель дёргается при перемещении — выключите в Virtual Desktop SSW. SlimeVR при этом не меняется:
SlimeWrist подключается к SlimeVR Server так же, как его собственное окно (порт 21110).

## Установка

На странице [Releases](https://github.com/Skrebi-Vishe/SlimeWrist/releases/latest) два варианта — выберите любой:

- **Установщик** `SlimeWrist-Setup.exe` — проще всего: запустите и нажимайте «Далее». Появятся ярлыки
  в меню «Пуск» и на рабочем столе, удалить можно через «Параметры → Приложения».
- **Без установки** `SlimeWrist-portable.zip` — распакуйте в любое место (получится папка `SlimeWrist`)
  и запустите в ней `SlimeWrist.exe`.

Python не нужен.

Нужны Windows 10/11, SteamVR и SlimeVR Server (проверено с v21.1.0).

## Как пользоваться

1. Запустите SlimeVR Server, затем SlimeWrist — лучше до включения трекеров, чтобы отсчёт прогрева был точным.
2. Включите трекеры и положите их на ровную поверхность до готовности.
3. Запустите SteamVR и посмотрите на запястье, как на часы.

Настройки — кнопка с ползунками на панели или вкладка «Настройки» в окне ПК. Сообщения и ошибки
пишутся в `slimewrist.log` рядом с программой — его удобно приложить к вопросу.

Статус прогрева показывает стабильность температуры, но не качество калибровки гироскопа.
Подробнее о подготовке трекеров — в [гайде по SlimeVR](https://skrebi-vishe.github.io/Skrebi-Vishe/Slime-VR-setup/).

## Запуск из исходников

Нужен Python 3.10 или новее.

```
pip install -r requirements.txt
python main.py             # VR-панель и окно на ПК
python main.py --desktop   # только окно на ПК, без шлема
python main.py --panel     # панель с руки в обычном окне: мышь вместо луча
python main.py --demo      # демо-данные: без сети и без config.json
```

То же самое делают `установка.bat`, `запуск.bat`, `проверка без шлема.bat` и `проверка панели.bat`.

Сборка portable-версии: `собрать приложение.bat` (PyInstaller ставится сам, результат — в папке `release`).
Нативная часть для подсветки фона (`native/ambient_gpu.cpp`) уже собрана в `slimewrist/assets/ambient_gpu.dll`;
пересобрать её можно через `tools/build_native.ps1` (нужны MSVC и Windows SDK).

Тесты: `python -m unittest discover -s tests`. Стиль кода: `ruff check .`

## Устройство

| Файл | Что делает |
|---|---|
| `main.py` | запуск, ключи командной строки |
| `slimewrist/app.py` | главный цикл: данные SlimeVR → картинка панели → SteamVR и окно ПК |
| `slimewrist/slime.py`, `ws.py`, `solarxr.py` | связь с SlimeVR Server по SolarXR |
| `slimewrist/model.py`, `looks.py` | состояние трекеров: порядок по телу, прогрев, предупреждения |
| `slimewrist/wrist_panel.py`, `settings_page.py`, `panel.py` | рисование панели на запястье (Pillow) |
| `slimewrist/overlay.py`, `notices.py` | оверлей SteamVR, луч и уведомления |
| `slimewrist/pc/` | окно на ПК (PySide6): заголовок, обзор, настройки, справка |
| `slimewrist/config.py` | настройки в `config.json` рядом с программой |
| `slimewrist/updater.py` | проверка новых версий на GitHub и установка по кнопке |

## Благодарности

- Значки частей тела и сбросов — из [SlimeVR](https://github.com/SlimeVR/SlimeVR-Server) (MIT, см. `slimewrist/icons/LICENSE-SlimeVR-MIT.txt`).
- Значки интерфейса — [Lucide](https://lucide.dev) (ISC, см. `slimewrist/icons/UI_ICONS.md`).

## Участие

Нашли ошибку или есть идея — откройте [issue](https://github.com/Skrebi-Vishe/SlimeWrist/issues/new/choose).
Как прислать изменения — в [CONTRIBUTING.md](CONTRIBUTING.md), история версий — в [CHANGELOG.md](CHANGELOG.md).
Устройство проекта и правила для ИИ-помощников (Codex, Claude) — в [AGENTS.md](AGENTS.md).

## Автор

SlimeWrist придумал и разработал **Skrebi** (Skrebi-Vishe) — [github.com/Skrebi-Vishe](https://github.com/Skrebi-Vishe).
Копии и переделки сохраняют имя автора и текст лицензии, см. [AUTHORS](AUTHORS) и [NOTICE](NOTICE).

## Лицензия

[MIT](LICENSE) — открытый код: его можно свободно использовать, менять и распространять.
Условие одно: сохранить имя автора — Skrebi (Skrebi-Vishe) — и текст лицензии.

SlimeWrist — независимый проект сообщества, не связанный с командой SlimeVR.
