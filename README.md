# PriceLens

Оверлей-подсказка цен для **Path of Exile 2** (Windows): распознаёт предмет в тултипе по OCR
и показывает цену с [poe.ninja](https://poe.ninja) поверх игры.

> This product isn't affiliated with or endorsed by Grinding Gear Games in any way.

## Возможности

- Сканирование по кнопке (режим по умолчанию): один снимок экрана на одно нажатие
  `Ctrl+F` или назначенной клавиши/кнопки мыши.
- Распознавание названия предмета через Windows OCR (`ru`), словарь русских названий
  (`cache/ru_names.json`) с нечётким поиском и резервными масштабами OCR.
- Плашка с названием (EN/RU), ценой в Divine / Chaos / Exalted, курсами валют, временем
  последнего обновления прайса, версией и стрелкой доступного обновления.
- Цены poe.ninja по 15 категориям предметов, кэширование с ETag, автообновление раз в 10 минут
  и ручное обновление из трея или настроек.
- Окно настроек из трея: вкладки «Сканирование», «Цены», «Обновления», «О программе»
  (с историей изменений из `CHANGELOG.md`).
- Автоматическое обновление самого приложения с GitHub Releases (в собранном `.exe`).
- Запуск в одном экземпляре; оверлей активен только когда в фокусе окно Path of Exile 2.

## Требования

- Windows 10/11.
- Path of Exile 2 (окно с заголовком, содержащим `Path of Exile 2`).
- Для OCR — установленный в системе язык распознавания `ru`.

## Установка

1. Откройте [Releases](https://github.com/dzaruman/PriceLens/releases).
2. Скачайте архив `PriceLens-vX.Y.Z.zip` нужной версии.
3. Распакуйте в любую папку и запустите `PriceLens.exe`.

В архиве есть необходимые файлы приложения, словарь названий `cache/ru_names.json` и иконки
`cache/icons/` (графика принадлежит Grinding Gear Games и не входит в лицензию MIT).
Цены и ETag в архив не входят: цены загружаются с poe.ninja при первом запуске,
а при отсутствии иконки используется встроенный значок.

## Использование

1. Запустите `PriceLens.exe` — иконка появится в системном трее.
2. Запустите Path of Exile 2.
3. Наведите курсор на предмет в тултипе и нажмите `Ctrl+F`.
4. Плашка с ценой появится рядом с курсором; при движении курсора она скрывается.

Меню трея:

- **Настройки…** — горячая клавиша/кнопка мыши, обновление цен, проверка обновлений,
  история изменений;
- **Обновить цены сейчас**;
- **Проверить обновления** / **Обновить до v… и перезапустить** (если есть новая версия);
- **О программе**;
- **Выход**.

## Конфигурация

Файл `config.json` лежит рядом с `PriceLens.exe`. Основные параметры:

| Параметр | По умолчанию | Описание |
|---|---|---|
| `scan_mode` | `"hotkey"` | Режим сканирования: только `"hotkey"` (по кнопке) |
| `scan_hotkey` | `"Ctrl+F"` | Клавиша/комбинация/кнопка мыши для сканирования |
| `league` | `"Conquerors of Wraeclast"` | Лига poe.ninja |
| `refresh_minutes` | `10` | Интервал автообновления цен, мин |
| `update_enabled` | `true` | Проверять обновления приложения |
| `update_check_minutes` | `60` | Интервал проверки обновлений, мин |
| `game_title` | `"Path of Exile 2"` | Часть заголовка окна игры |
| `capture_size` | `[1500, 1000]` | Размер области экрана вокруг курсора для OCR |
| `ocr_language` | `"ru"` | Язык Windows OCR |
| `ocr_scale` | `1.25` | Масштаб кадра для OCR (ручной режим) |
| `ocr_scale_auto` | `true` | Подбирать масштаб OCR по разрешению основного монитора (1080p → 1.67, 1440p → 1.25, 4K → 1.0) |
| `fuzzy_threshold` | `0.88` | Порог нечёткого совпадения названия |
| `overlay_offset` | `[18, 20]` | Отступ плашки от курсора |
| `debug` | `false` | Сохранять отладочные кадры в `debug/` |

## Запуск из исходников

```powershell
python -m venv .venv
.venv\Scripts\activate
pip install pillow mss pywin32 pystray requests pytest pyinstaller
pip install winrt-runtime winrt-Windows.Media.Ocr winrt-Windows.Globalization winrt-Windows.Graphics.Imaging winrt-Windows.Storage.Streams
python main.py
```

`config.json` и `cache/` в git не входят. При первом запуске используются значения по умолчанию,
а цены сохраняются в `cache/prices.json`. Чтобы появились русские названия предметов, после
первого получения цен выполните:

```powershell
python tools/build_dictionary.py
```

и перезапустите приложение.

## Структура проекта

```
main.py                  точка входа (single instance + логи в overlay.log)
pricelens/
  app.py                 основной цикл: сканирование, OCR, показ плашки
  config.py              значения по умолчанию, миграция scan_mode
  screen.py              захват области вокруг курсора, проверка активного окна
  recognizer.py          Windows OCR
  dictionary.py          словарь названий и нечёткий поиск
  ninja_client.py        загрузка цен poe.ninja и кэш
  prices.py              форматирование цен и курсов
  overlay.py             отрисовка и показ плашки (Win32 layered window)
  hotkey.py              горячие клавиши и кнопки мыши
  tray.py                иконка и меню в системном трее
  settings_window.py     окно настроек
  updater.py             автообновление с GitHub Releases
  single_instance.py     защита от второго запуска
  changelog.py           чтение CHANGELOG.md для вкладки «О программе»
  version.py             версия и пометка сборки
tests/                   тесты pytest
tools/
  build_release.py       сборка релиза и публикация на GitHub
  build_dictionary.py    сборка словаря ru_names.json из poe2db
  make_icon.py           генерация иконки
assets/                  иконка и логотип
CHANGELOG.md             история изменений (Keep a Changelog)
README.md                этот файл
LICENSE                  лицензия MIT на код проекта
THIRD_PARTY_NOTICES.md   лицензии сторонних библиотек и оговорки по данным
```

## Разработка

```powershell
python -m pytest tests -q
python tools/build_release.py
```

`tools/build_release.py` бампит patch-версию в `pricelens/version.py`, переносит раздел
`Unreleased` из `CHANGELOG.md`, прогоняет тесты, собирает onedir-сборку в
`releases/PriceLens-vX.Y.Z/` и zip. В zip попадают `PriceLens.exe`, `_internal/`, `assets/`,
`config.json`, `CHANGELOG.md`, `cache/ru_names.json` и `cache/icons/`; цены и ETag не упаковываются.
Перед сборкой закройте запущенный `PriceLens.exe`.

Флаги: `--no-bump` — пересобрать текущую версию без бампа; `--publish` — загрузить zip в GitHub
Releases (используется только по явной команде).

## Источники данных и ограничения

- Цены и курсы загружаются с публичных economy-эндпоинтов poe.ninja с использованием ETag и
  кэша; см. [poe.ninja Terms](https://poe.ninja/terms) и [poe.ninja API Reference](https://poe.ninja/docs/api).
- Чтение экрана выполняется только по нажатию клавиши или кнопки мыши — один снимок на нажатие.
- Игра и её материалы принадлежат Grinding Gear Games; проект не связан с GGG и не одобрен ею.

## Лицензия

Код проекта распространяется под лицензией MIT — см. [LICENSE](LICENSE).
Лицензии сторонних библиотек перечислены в [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md).
Данные и материалы Path of Exile, poe.ninja и poe2db, включая игровые иконки, под лицензию MIT
не попадают.
