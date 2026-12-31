# Чужие материалы / Third-party material

## `ec_emulator/`

Копия части проекта ite-ec-emulator 1.0.0, коммит `9556524`, лицензия MIT (`ec_emulator/LICENSE`).
Взяты `cpu`, `nds32`, `board`, `smbus`, `laptop`, `versions`, `x409ja`, `keynames`. Изменено:

- `versions.py`: добавлены отпечатки и адреса шести прошивок X415EA и X515 (`OTHER_BOARDS`), три приметы для поиска адресов в незнакомых прошивках этой семьи;
- `cpu.py`: размер блока (`block_limit`) и остановка (`halt`) для шага по одной команде; карта «строка → адрес команды» (`line_map`); собранные блоки запоминаются на весь процесс;
- `smbus.py`: имена битов ошибок и ответ «никого нет» в режиме сырого I2C (0x20, раньше отдавалась «ошибка шины» 0x08);
- `__init__.py`: номер версии.

A copy of a part of ite-ec-emulator 1.0.0 (MIT), commit `9556524`, with the changes listed above.

## Pyodide

Только в собранном сайте (`tools/build_site.py`), в проекте его нет: пять неизменённых файлов Pyodide 314.0.8, лицензия MPL-2.0. Исходный код:
https://github.com/pyodide/pyodide/tree/314.0.8. Внутри него CPython (лицензия PSF) и части Emscripten (MIT). В папке сайта рядом лежит `NOTICE.txt`.

Only in the built site, never in this repository: five unchanged files of Pyodide 314.0.8 (MPL-2.0), source code at the address above.

## Прошивки / Firmware

Принадлежат ASUS и ITE Tech. Здесь их нет: только размеры, адреса и отпечатки SHA-256. Файл загружает сам пользователь.
Firmware belongs to ASUS and ITE Tech and is not included.

## Имена / Names

Имена регистров зарядника взяты из открытого даташита TI BQ24780S, ячеек батареи — из стандарта Smart Battery Data.
Имена сигналов платы — список слов в `x415sim/signals_en.json` и `signals_ru.json`, без схемы, чертежей и номеров деталей.
Проект не связан с ASUS, ITE Tech, Andes Technology, Texas Instruments и Intel.
