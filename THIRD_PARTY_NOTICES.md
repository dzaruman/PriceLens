# Сторонние компоненты и уведомления

Код PriceLens распространяется под лицензией MIT (см. `LICENSE`). В собранном приложении
используются сторонние библиотеки под собственными лицензиями.

## Библиотеки в сборке

| Компонент | Лицензия | Назначение |
|---|---|---|
| [requests](https://github.com/psf/requests) | Apache-2.0 | HTTP-запросы к poe.ninja и GitHub |
| [Pillow](https://python-pillow.org/) | MIT-CMU | обработка изображений и отрисовка плашки |
| [mss](https://github.com/BoboTiG/python-mss) | MIT | захват области экрана |
| [pywin32](https://github.com/mhammond/pywin32) | PSF | Win32 API (курсор, окна, монитор) |
| [pystray](https://github.com/moses-palmer/pystray) | LGPL-3.0 | иконка и меню в системном трее |
| [winrt-runtime и winrt-Windows.*](https://pypi.org/project/winrt-runtime/) | MIT | Windows OCR и работа с изображениями |
| [PyInstaller](https://pyinstaller.org/) | GPL-2.0-or-later с исключением | сборка исполняемого файла |

`pystray` используется как неизменённая библиотека, импортируемая из установленного пакета
и включаемая в сборку PyInstaller; исходный код PriceLens не является производной от неё.
Исключение PyInstaller явно разрешает собирать и распространять программы, не распространяемые
под GPL.

## Только для разработки

| Компонент | Лицензия |
|---|---|
| [pytest](https://pytest.org/) | MIT |

## Данные и игровые материалы

Следующие материалы **не входят** в лицензию MIT и принадлежат их правообладателям:

- Path of Exile 2, названия предметов, изображения и иконки — Grinding Gear Games;
- цены, курсы и API экономики — poe.ninja;
- словарь переводов и исходные иконки, собранные инструментом `tools/build_dictionary.py`, —
  poe2db и Grinding Gear Games.

This product isn't affiliated with or endorsed by Grinding Gear Games in any way.
