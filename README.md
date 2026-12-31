<!-- Language: English first, Русский ниже -->
<a id="en"></a>

# Interactive Laptop Board Simulator

**🇬🇧 English** · [🇷🇺 Русский](#ru)

**A laptop motherboard you can break, measure and repair in a web page, with the real firmware of its embedded controller running inside.**

The board is an ASUS X415EA. The firmware is not imitated: the original 128 KB program of the ITE IT5125E controller runs instruction by instruction. It decides when to charge, what to switch on and what each key means. Everything around it is a model you can touch: battery, adapter, charger, power rails, keyboard, fan. One small Python program, no installation, no packages, nothing leaves your computer.

> ▶️ **Run it in your browser, nothing to install → [open »](https://rom1ko315.github.io/interactive-laptop-board-simulator/)** You will need a BIOS file from the ASUS website, [where to get it](#start-en)
>
> ⬇️ **Download (zip, no install, needs Python 3.10+) → [latest release »](https://github.com/Rom1ko315/interactive-laptop-board-simulator/releases/latest)**
>
> 🧪 **Checked against a real board:** three logic analyser recordings of an ASUS X415EA, 14,098 lines. The simulator repeats 14,096 of them when the battery and the charger answer as recorded, and 14,089 when our own model answers. [What this does and does not prove](#checked-en)
>
> 🔗 **Grew out of → [ITE EC Emulator »](https://github.com/Rom1ko315/ite-ec-emulator)**, the engine that runs the controller
>
> ⚠️ **Independent project, not affiliated with or endorsed by ASUS.** ASUS is a trademark of its owner, used only to name the laptop model. The firmware is not included — see [rights and limits](#note-en).

![The bench: the laptop, its values and the talk on the bus](docs/screenshots/en-bench.png)

## What you can do

- **Change one byte of the firmware and see another letter appear** on the keyboard. A live hex editor, on a running controller.
- **Pull the adapter, drain the battery, heat the processor.** The controller reacts by itself: you read its orders to the charger in plain words and in raw bytes.
- **Drag any value and watch the others follow.** Battery volts pull the charge and both cells, processor watts pull the adapter current and the temperature. Close the lock on a row, and it keeps its number whatever the rest says. On a current sensor that makes a sensor that lies.
- **Cut a trace, short it to ground, delay a signal, kill a power rail.** The laptop stalls where a real one would, and the page says what it is waiting for.
- **Put a multimeter on any rail or signal** and see what is there now and what should be.
- **Ask "is it really because of this?"** The simulator repeats the whole run with and without your change and shows only the difference.
- **Drop another BIOS file** and get a passport of its controller firmware: keys, thresholds, delays, what differs from the native one.
- **Save a run or copy a link.** It repeats to the byte on the same firmware and the same `board_values.json`; if either differs, the page says so.

![Circuit and rails: every voltage, a multimeter and faults to create](docs/screenshots/en-board.png)

<a id="start-en"></a>

## Start

**In the browser.** Get a BIOS file from the [ASUS X415EA page](https://www.asus.com/supportonly/x415ea/helpdesk_bios/), open [the simulator](https://rom1ko315.github.io/interactive-laptop-board-simulator/) and drop the zip on it. Version 305 or 300 is the best choice. The file stays in your browser. About 13 MB are loaded the first time.

**On your computer**, about one and a half times faster:

1. Download the zip from the [latest release](https://github.com/Rom1ko315/interactive-laptop-board-simulator/releases/latest) and unpack it.
2. In that folder run `python run.py --open`. The page opens at `http://127.0.0.1:8810`.
3. Get a BIOS file from the [ASUS X415EA page](https://www.asus.com/supportonly/x415ea/helpdesk_bios/) and drop the zip on the page. **Version 305 or 300** holds the firmware most of the work was done with. A dump of your own chip works too.

Nothing here writes to your laptop: files are only read.

**How the browser version works.** Python itself is loaded into the page (Pyodide), so there is no server that could see your file. The answers are the same. To have your own copy, build the folder with `python tools/build_site.py --pyodide <archive>` and put it on any web server. Checked in Chrome, Edge and Firefox on Windows, not in Safari or on a phone.

<a id="checked-en"></a>

## How it was checked

The laptop arrived without sound and typed wrong letters. Its chip held the firmware of another model, X515EAU. Before it was repaired, a logic analyser recorded how that firmware talks to the charger, the battery and the temperature sensor of the real board.

- **Recordings.** 14,096 of 14,098 lines agree when the peripherals answer as recorded. Most of these lines are a routine poll of the battery once a second, so the harder number is this: of 96 reactions to events, 94 agree. Two lines remain unexplained.
- **Blind exams.** Predictions were committed before the files were downloaded. An official BIOS nobody had opened: 5 of 5 hard questions, 8 of 12 general ones. All four misses were ours, not the firmware's, and are fixed. Six more BIOS versions: everything agreed, though only one of them held a firmware we had not seen.
- **A prediction from code.** The model found a branch that briefly orders 2.30 A when the adapter returns. The native firmware has no such branch. The step was then found in the recording, 0.94 s after the return, as computed.
- **Keyboard.** The letters each key would type with the foreign firmware were predicted before the test. On the video 23 keys can be read together with their result, and all 23 agree. The down arrow, checked separately, was a miss of ours.
- **Multimeter.** Rails and charger pins were measured on the repaired board. The page shows which numbers are measured, which come from a datasheet and which are only expected.
- **Repair.** The native image was assembled and written on 31 December 2026: the sound came back and the keyboard types correctly.

**What this does not prove:** the recordings were made with the foreign firmware, the native one has not been recorded yet. The battery curve is fitted between 14 and 45 % charge, the rest is assumed. A model is not a board: use it to decide where to measure, not instead of measuring.

## The same chip runs a Doom-style shooter

In the neighbouring project the same IT5125E on this very board runs **PROGAR**, our own first-person shooter: walls, enemies, collisions and keys are computed by the keyboard controller in its own memory, while the stock firmware keeps doing its job next to it. The Core i3 computes nothing for the game, it only puts the finished picture on the screen. [Video and how it works »](https://github.com/Rom1ko315/ite-ec-emulator/blob/main/progar/README.md)

<a id="ai-en"></a>

> ## 🤖 This would not exist without today's AI models
>
> *"This would have been impossible if modern neural networks were not so amazing and did not give such boundless possibilities, like this one."* (the owner)
>
> **Claude Code, Codex and Antigravity** worked on it together with one laptop repairer:
>
> | Who | Model | What it did |
> |---|---|---|
> | **The owner** | a human :) | the idea, the laptop, the soldering, every recording and measurement, flashing the chip, every decision |
> | **Claude Code** | Claude Opus 5.6 | led the work: the simulator, its physics, the page, its English text, the version that runs inside a browser, the tests, the blind exams, and the clean firmware image that repaired the laptop |
> | | Claude Fable 5.2 | reviewed the hardware against datasheets; compared the simulator with the recordings line by line; compiled the glossary of terms |
> | | Claude Sonnet 5.6 | translated the notes on experiments with a live board |
> | **Codex** | GPT-6.3 Astra | attacked the physics again and again and found most of its bugs; proofread the English, 280 remarks; planted bugs our tests missed; found a hidden branch in the firmware from its code alone; read the keyboard video frame by frame |
> | **Antigravity** | Gemini 4 Neon | reviewed the page through the eyes of a newcomer; found the swapped battery cells; listened to the owner's voice on the video |
> | | Gemini 4 Carbon | judged the whole: what is strong, what to drop, where more modelling could no longer be checked; second proofreading of the English |
>
> 📊 Tokens, models, hours and every task: **[docs/STATS.md](docs/STATS.md)**

## Improving it with an AI agent

The repository is meant to be changed by an agent. [AGENTS.md](AGENTS.md) explains the parts, the rules and the checks. Good first tasks: put your own measurements into `board_values.json`, add a firmware of the same family, teach it another board.

<a id="note-en"></a>

## Rights and limits

- **The firmware belongs to ASUS and ITE Tech and is not here.** The repository holds only sizes, addresses and SHA-256 fingerprints. No schematics or board files either.
- Tested on Windows 11 with Python 3.10 and 3.14 and six firmware versions of the X415EA and X515EA family. Another model may start or may stop at once; the page says which.
- Do not repeat the experiments on a live board without reading [docs/hardware_checks.md](docs/hardware_checks.md): some would burn it.
- License: MIT for our code, see [THIRD-PARTY.md](THIRD-PARTY.md) for the rest.

---

<a id="ru"></a>

# 🇷🇺 Русский

[🇬🇧 English](#en) · **🇷🇺 Русский**

**Плата ноутбука, которую можно ломать, мерить и чинить прямо на странице, а внутри работает настоящая прошивка её мультиконтроллера.**

Плата — ASUS X415EA. Прошивка не изображается: родная программа контроллера ITE IT5125E, 128 КБ, выполняется команда за командой. Она решает, когда заряжать, что включать и какая клавиша что печатает. Всё вокруг — модель, которую можно трогать: батарея, блок, зарядник, питания, клавиатура, вентилятор. Одна небольшая программа на Python, без установки и пакетов, наружу ничего не отправляется.

> ▶️ **Запустить прямо в браузере, ничего не устанавливая → [открыть »](https://rom1ko315.github.io/interactive-laptop-board-simulator/?lang=ru)** Понадобится файл BIOS с сайта ASUS, [где взять](#start-ru)
>
> ⬇️ **Скачать (zip, без установки, нужен Python 3.10+) → [последний релиз »](https://github.com/Rom1ko315/interactive-laptop-board-simulator/releases/latest)**
>
> 🧪 **Сверено с настоящей платой:** три записи логического анализатора с ASUS X415EA, 14 098 строк. Симулятор повторяет 14 096, когда батарея и зарядник отвечают записанным, и 14 089, когда отвечает наша модель. [Что это доказывает, а что нет](#checked-ru)
>
> 🔗 **Вырос из → [ITE EC Emulator »](https://github.com/Rom1ko315/ite-ec-emulator)**, это движок, который выполняет прошивку
>
> ⚠️ **Независимый проект, с ASUS не связан и ею не одобрен.** ASUS — товарный знак владельца, назван только для указания модели. Прошивки здесь нет — см. [права и ограничения](#note-ru).

![Стенд: ноутбук, его значения и разговор на шине](docs/screenshots/ru-bench.png)

## Что можно делать

- **Поменять один байт прошивки и увидеть, что клавиша печатает другую букву.** Живой hex-редактор на работающем контроллере.
- **Выдернуть блок, посадить батарею, нагреть процессор.** Контроллер реагирует сам, а его приказы заряднику видны обычными словами и сырыми байтами.
- **Двинуть одно значение и смотреть, как едут остальные.** Напряжение батареи тянет заряд и обе банки, ватты процессора — ток блока и температуру. Закрыли замок у строки, и она держит своё число вопреки остальным. Так датчик тока начинает врать, как неисправный.
- **Перерезать дорожку, замкнуть её на землю, задержать сигнал, убить питание.** Ноутбук встанет там, где встал бы настоящий, а страница скажет, чего он ждёт.
- **Поставить мультиметр** на любое питание или сигнал: сколько сейчас и сколько должно быть.
- **Спросить «точно из-за этого?»** Симулятор повторит весь прогон с вашим изменением и без него и покажет только разницу.
- **Бросить на страницу другой BIOS** и получить паспорт его прошивки: клавиши, пороги, задержки, отличия от родной.
- **Сохранить прогон или скопировать ссылку.** На той же прошивке и с тем же `board_values.json` повторится байт в байт; если что-то из них другое, страница скажет.

![Схема и питания: все напряжения, мультиметр и поломки на выбор](docs/screenshots/ru-board.png)

<a id="start-ru"></a>

## Как запустить

**В браузере.** Скачайте BIOS со [страницы ASUS X415EA](https://www.asus.com/supportonly/x415ea/helpdesk_bios/), откройте [симулятор](https://rom1ko315.github.io/interactive-laptop-board-simulator/?lang=ru) и бросьте архив на страницу. Лучше всего версия 305 или 300. Файл остаётся в вашем браузере. В первый раз загрузится около 13 МБ.

**На компьютере**, примерно в полтора раза быстрее:

1. Скачайте zip из [последнего релиза](https://github.com/Rom1ko315/interactive-laptop-board-simulator/releases/latest) и распакуйте.
2. В этой папке выполните `python run.py --open`. Откроется `http://127.0.0.1:8810`, русский язык включается справа вверху.
3. Скачайте BIOS со [страницы ASUS X415EA](https://www.asus.com/supportonly/x415ea/helpdesk_bios/) и перетащите архив на страницу. **В версиях 305 и 300** лежит прошивка, с которой сделана большая часть работы. Подойдёт и дамп своего чипа.

В ваш ноутбук ничего не записывается: файлы только читаются.

**Как работает версия для браузера.** Python загружается прямо в страницу (Pyodide), поэтому сервера, который мог бы увидеть ваш файл, просто нет. Ответы те же. Для своей копии соберите папку командой `python tools/build_site.py --pyodide <архив>`, подойдёт любой веб-сервер. Проверено в Chrome, Edge и Firefox на Windows, в Safari и на телефоне — нет.

<a id="checked-ru"></a>

## Как проверяли

Ноутбук пришёл без звука и печатал не те буквы. В его чипе лежала прошивка другой модели, X515EAU. До ремонта логический анализатор записал, как она разговаривает с зарядником, батареей и датчиком температуры на настоящей плате.

- **Записи.** Когда батарея и зарядник отвечают записанным, совпадает 14 096 строк из 14 098. Большинство из них — обычный опрос батареи раз в секунду, поэтому строже другое число: из 96 реакций на события совпали 94. Две строки не объяснены.
- **Экзамены вслепую.** Предсказания сохранены до скачивания файлов. Официальный BIOS, который никто не открывал: 5 из 5 трудных ответов, 8 из 12 общих. Все четыре промаха были ошибками симулятора и исправлены. Ещё шесть версий BIOS: сошлось всё, но незнакомая прошивка среди них была одна.
- **Предсказание по коду.** Модель нашла ветку, которая при возврате блока ненадолго заказывает 2,30 А. В родной прошивке такой ветки нет. Потом эта ступень нашлась в записи, через 0,94 с после возврата, как и посчитали.
- **Клавиатура.** Что напечатает каждая клавиша с чужой прошивкой, записали до проверки. На видео вместе с ответом видны 23 клавиши, совпали все 23. Стрелка вниз, проверенная отдельно, оказалась нашим промахом.
- **Мультиметр.** Питания и выводы зарядника измерены на починенной плате. На странице видно, какие числа измерены, какие из даташита, а какие только ожидаются.
- **Ремонт.** Родной образ собран и записан 31 декабря 2026 года: звук вернулся, клавиатура печатает верно.

**Чего это не доказывает:** записи сделаны с чужой прошивкой, с родной записей ещё нет. Кривая батареи подогнана между 14 и 45 % заряда, остальное — допущение. Модель не плата: она подсказывает, где мерить, а не заменяет замер.

## На этом же чипе идёт шутер в духе Doom

В соседнем проекте тот же IT5125E на этой самой плате выполняет **PROGAR**, нашу собственную игру: стены, врагов, столкновения и клавиши считает контроллер клавиатуры в своей памяти, а штатная прошивка рядом продолжает работать. Core i3 для игры ничего не считает, только выводит готовую картинку на экран. [Видео и как это устроено »](https://github.com/Rom1ko315/ite-ec-emulator/blob/main/progar/README.md)

<a id="ai-ru"></a>

> ## 🤖 Без современных нейросетей этого бы не было
>
> *«Это было бы невозможно, если бы современные нейросети не были такими потрясающими и дающими настолько безграничные возможности, такие как это».* (владелец)
>
> Над проектом вместе с одним мастером по ноутбукам работали **Claude Code, Codex и Antigravity**:
>
> | Кто | Модель | Что сделал |
> |---|---|---|
> | **Владелец** | человек :) | идея, ноутбук, пайка, все записи и замеры, прошивка чипа, все решения |
> | **Claude Code** | Claude Opus 5.6 | вёл работу: симулятор, физика, страница и её английский текст, версия для браузера, тесты, экзамены вслепую и чистый образ, который починил ноутбук |
> | | Claude Fable 5.2 | проверил железо по даташитам; сверил симулятор с записями строка за строкой; составил словарь терминов |
> | | Claude Sonnet 5.6 | перевёл заметки об опытах на живой плате |
> | **Codex** | GPT-6.3 Astra | раз за разом проверял физику и нашёл большинство ошибок; вычитал английский, 280 замечаний; подсаживал ошибки, которых не ловили наши тесты; по одному коду нашёл скрытую ветку прошивки; разобрал видео с клавиатурой по кадрам |
> | **Antigravity** | Gemini 4 Neon | смотрел на страницу глазами новичка; нашёл перепутанные банки батареи; разобрал голос владельца на видео |
> | | Gemini 4 Carbon | оценил целое: что сильное, что убрать, где дальше моделировать уже нечем проверить; вторая вычитка английского |
>
> 📊 Токены, модели, часы и каждое задание: **[docs/STATS.md](docs/STATS.md#ru)**

## Как доработать под себя с помощью ИИ-агента

Репозиторий рассчитан на доработку агентом. В [AGENTS.md](AGENTS.md) описаны части, правила и проверки. С чего начать: вписать свои замеры в `board_values.json`, добавить прошивку того же семейства, научить другой плате.

<a id="note-ru"></a>

## Права и ограничения

- **Прошивка принадлежит ASUS и ITE Tech, здесь её нет.** В репозитории только размеры, адреса и отпечатки SHA-256. Схем и борд тоже нет.
- Проверено на Windows 11 с Python 3.10 и 3.14 и шестью прошивками семейства X415EA и X515EA. Прошивка другой модели может запуститься или сразу встать, страница скажет, что вышло.
- Не повторяйте опыты на живой плате, не прочитав [docs/hardware_checks.md](docs/hardware_checks.md#ru): некоторые её сожгут.
- Лицензия: MIT на наш код, об остальном — [THIRD-PARTY.md](THIRD-PARTY.md).
