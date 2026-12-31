<a id="en"></a>

# How much work it took: tokens, models, time

**🇬🇧 English** · [🇷🇺 Русский](#ru) · [← README](../README.md)

One laptop repairer and several AI models made three things in a little over a day: the EC emulator, the laptop simulator and the game PROGAR. The numbers were counted from the logs of the sessions themselves. **The count stops at 19:33 on 31 December 2026, local time;** later fixes and this page are not in it. The totals cover all three; the list of tasks below is about this repository, [the rest is in the neighbouring one](https://github.com/Rom1ko315/ite-ec-emulator/blob/main/docs/STATS.md#en).

## In short

- **6.00 million tokens** written by Claude, including its advisor.
- **1.48 million** tokens of GPT-6.3 Astra and **1.08 million** of the two Gemini models, reading and writing together.
- **The simulator took the most:** 59% of what Claude wrote, without the advisor. The game was the cheapest: the emulator and the study of the firmware were already there.
- **Each of the three models wrote its own emulator from scratch in 20–28 minutes.** The rest of the time went into checking, describing and hardware.
- **From the first question to the open simulator:** from 18:13 on 30 December to 19:24 on 31 December.

## Claude: tokens by project

"Written" is answers, code and thinking. "New reading" was loaded for the first time, or again after a long pause. "From cache" is the same conversation read again at every step: a huge number with no new work in it.

| Project | Answers | Written | of it thinking | New reading | From cache |
|---|--:|--:|--:|--:|--:|
| EC emulator | 567 | 1,136,695 | 279,499 | 4,741,906 | 221M |
| Live board capture | 368 | 496,381 | 123,749 | 1,689,375 | 134M |
| Laptop simulator | 1,645 | 2,990,724 | 983,992 | 19,261,168 | 675M |
| PROGAR, the game | 245 | 461,688 | 98,508 | 1,333,018 | 108M |
| **Total** | 2,825 | 5,085,488 | 1,485,748 | 27,025,467 | 1138M |

The recordings from the live board serve both the emulator and the simulator, so they have a line of their own. The repair of that laptop is in it too.

## By model

| Model | Written | New reading | From cache | Share of what Claude wrote |
|---|--:|--:|--:|--:|
| Claude Opus 5.6 | 4,141,932 | 22,862,332 | 980M | 81.4% |
| Claude Fable 5.2 | 910,484 | 3,792,767 | 156M | 17.9% |
| Claude Sonnet 5.6 | 21,720 | 276,124 | 1.45M | 0.4% |
| Claude Haiku 5.5 | 11,352 | 94,244 | 113K | 0.2% |
| Claude Fable 5.2 as the advisor | 910,835 | 14,759,335 | — | on top of the total |

The advisor is a built-in second look: it reads the whole conversation anew each time, 47 times in all, so it reads a lot.

| Model | Where | Runs | Tokens in all | of it written | Minutes |
|---|---|--:|--:|--:|--:|
| GPT-6.3 Astra | Codex | 12 | 1,476,881 | not reported | 103 |
| Gemini 4 Neon | Antigravity | 6 | 501,214 | 171,771 | 21 |
| Gemini 4 Carbon | Antigravity | 5 | 583,125 | 264,006 | 42 |

Here the cache is not included. These numbers can be compared with each other, but not with the cache of Claude.

## Time

| Project | When | Lead model | Helpers | Number of helpers | Messages of the owner |
|---|---|--:|--:|--:|--:|
| EC emulator | 30 Dec 18:13–20:28 and 21:32–21:51, 31 Dec 05:45–06:41 | 1.7 h | 3.1 h | 11 | 33 |
| Live board capture | 30 Dec 23:17 – 31 Dec 02:09 | 2.1 h | 1.0 h | 5 | 80 |
| Laptop simulator | 31 Dec 02:09–19:33, with breaks | 4.2 h | 17.8 h | 15 | 60 |
| PROGAR, the game | 31 Dec 08:32–11:47, edits 19:14–19:27 | 2.0 h | 0.5 h | 2 | 24 |

Working time is approximate: pauses over five minutes are left out. Helpers worked side by side, so their hours add up to more than the clock on the wall. Messages include pressed buttons.

## Every task of the helpers

The owner gave the ideas and the turns, did the soldering, the recordings and the measurements, and made every decision. Claude Opus 5.6 led: it wrote the tasks, read the results, ran the checks and put everything together. Everyone below got one narrow task.

### Laptop simulator

| Claude model | What it did | Written | New reading | Minutes |
|---|---|--:|--:|--:|
| Opus 5.6 | The first working simulator and fixes after the first reviews. The largest job of a helper | 736,842 | 3,707,380 | 266 |
| Fable 5.2 | Ideas, eight of them tried by running | 88,436 | 223,311 | 25 |
| Opus 5.6 | Power rails: datasheets and logic | 81,351 | 1,228,545 | 21 |
| Opus 5.6 | The charger and the CPU supply | 69,822 | 1,006,876 | 15 |
| Opus 5.6 | Digital chips and protocols | 87,961 | 974,166 | 20 |
| Fable 5.2 | Compared the model with the boardview, datasheets and recordings: 15 findings | 142,035 | 1,012,833 | 35 |
| Fable 5.2 | Proved that it can run in a browser. Found a delay of 120–140 ms and compared three recordings: 14,096 lines of 14,098 | 350,493 | 1,510,768 | 162 |
| Opus 5.6 | Fixes after the second review, 222 tests | 128,712 | 1,443,446 | 111 |
| Opus 5.6 | Twelve measurements and the comparison in time | 104,425 | 940,119 | 64 |
| Opus 5.6 | Sliders that pull each other, locks, the raw log: the owner's remark | 130,305 | 1,079,314 | 107 |
| Fable 5.2 | Glossary of English terms from datasheets | 115,841 | 406,759 | 29 |
| Opus 5.6 | About 1,800 texts of the page in English | 147,689 | 1,438,016 | 38 |
| Opus 5.6 | The new page, the firmware passport, two languages | 197,233 | 1,394,365 | 79 |
| Opus 5.6 | The version inside a browser, without a server | 107,927 | 840,881 | 89 |
| Sonnet 5.6 | Notes on experiments with a live board in English | 11,731 | 142,310 | 5 |

| Other models | Task | Tokens in all | Minutes |
|---|---|--:|--:|
| GPT-6.3 Astra | ideas | 12,498 | 1 |
| GPT-6.3 Astra | first attempt to break the simulator | 96,989 | 9 |
| GPT-6.3 Astra | review of the physics, 49 findings | 262,063 | 16 |
| GPT-6.3 Astra | search for the hidden 2.30 A branch | 163,282 | 10 |
| GPT-6.3 Astra | second review, planted bugs | 244,498 | 19 |
| GPT-6.3 Astra | keyboard video, frame by frame | 107,905 | 9 |
| GPT-6.3 Astra | proofreading of the English, 280 remarks | 134,532 | 8 |
| Gemini 4 Neon | the page through the eyes of a newcomer | 138,560 | 4.7 |
| Gemini 4 Neon | second round of ideas | 143,910 | 2.8 |
| Gemini 4 Neon | second opinion on the clean firmware image | 24,424 | 1.1 |
| Gemini 4 Neon | the voice on the video | 74,063 | 5.2 |
| Gemini 4 Carbon | ideas | 59,550 | 7.0 |
| Gemini 4 Carbon | second round of ideas, judging the whole | 148,894 | 4.1 |
| Gemini 4 Carbon | second proofreading of the English | 200,668 | 13.8 |

### Live board capture

| Claude model | What it did | Written | New reading | Minutes |
|---|---|--:|--:|--:|
| Opus 5.6 | Recording plan: which lines and why | 38,068 | 255,801 | 11 |
| Opus 5.6 | How to show a live board | 42,646 | 219,608 | 10 |
| Opus 5.6 | Independent comparison of the recording with the prediction | 16,930 | 131,627 | 6 |
| Opus 5.6 | The page made of real recordings | 162,158 | 406,107 | 32 |
| Haiku 5.5 | Found the datasheet of the charger | 11,352 | 94,244 | 1 |

## How the work went

1. **A contest.** Three models wrote the emulator independently, a fourth, fresh one compared them. The differences showed where the surroundings had been invented.
2. **The prediction before the measurement.** Answers were written down before the recording, before the BIOS was downloaded and before the video. On the board 15 exchanges of 15 matched; on an unknown BIOS 5 hard questions of 5 and 8 general ones of 12; on the keyboard 23 keys of 23. The down arrow, checked separately, did not match.
3. **The one who wrote it does not check it.** One finds, another fixes, a third tries to break it again.
4. **Mistakes stay in sight.** Two lines of 14,098 are not explained, and the project says so.

## What is not counted

- The owner's own talks with the models outside these sessions, among them the one where the idea of the game was born.
- A few calls that broke off or came back empty: their tokens are not in the logs.
- Everything after 19:33 on 31 December.
- The border between the recording and the simulator is drawn by the clock, at 02:09, so it is approximate.

---

<a id="ru"></a>

# Сколько работы на это ушло: токены, модели, время

[🇬🇧 English](#en) · **🇷🇺 Русский** · [← README](../README.md)

Один мастер по ноутбукам и несколько нейросетей за сутки с небольшим сделали три вещи: эмулятор мультиконтроллера, симулятор ноутбука и игру PROGAR. Числа посчитаны по записям самих сессий. **Счёт остановлен в 19:33 31 декабря 2026 года, время местное:** более поздних правок и этой страницы в нём нет. Итоги общие на всё, а список заданий ниже — про этот репозиторий, [остальное в соседнем](https://github.com/Rom1ko315/ite-ec-emulator/blob/main/docs/STATS.md#ru).

## Коротко

- **6,00 млн токенов** написал Claude вместе с советником.
- **1,48 млн** токенов у GPT-6.3 Astra и **1,08 млн** у двух Gemini, чтение и ответ вместе.
- **Больше всего ушло на симулятор:** 59 % написанного Claude, без советника. Дешевле всех обошлась игра: эмулятор и разбор прошивки к ней уже были.
- **Свой эмулятор с нуля каждая из трёх моделей написала за 20–28 минут.** Остальное время ушло на проверку, описание и железо.
- **От первого вопроса до открытого симулятора:** с 18:13 30 декабря до 19:24 31 декабря.

## Claude: токены по проектам

«Написано» — ответы, код и размышления. «Новое чтение» — загруженное впервые или заново после долгой паузы. «Из кеша» — та же переписка, которую модель перечитывает на каждом шаге: число огромное, но новой работы в нём нет.

| Проект | Ответов | Написано | из них размышления | Новое чтение | Из кеша |
|---|--:|--:|--:|--:|--:|
| Эмулятор | 567 | 1 136 695 | 279 499 | 4 741 906 | 221 млн |
| Съёмка с живой платы | 368 | 496 381 | 123 749 | 1 689 375 | 134 млн |
| Симулятор ноутбука | 1 645 | 2 990 724 | 983 992 | 19 261 168 | 675 млн |
| Игра PROGAR | 245 | 461 688 | 98 508 | 1 333 018 | 108 млн |
| **Всего** | 2 825 | 5 085 488 | 1 485 748 | 27 025 467 | 1138 млн |

Записи с живой платы нужны и эмулятору, и симулятору, поэтому у них своя строка. В неё же попал и ремонт того ноутбука.

## По моделям

| Модель | Написано | Новое чтение | Из кеша | Доля написанного Claude |
|---|--:|--:|--:|--:|
| Claude Opus 5.6 | 4 141 932 | 22 862 332 | 980 млн | 81,4 % |
| Claude Fable 5.2 | 910 484 | 3 792 767 | 156 млн | 17,9 % |
| Claude Sonnet 5.6 | 21 720 | 276 124 | 1,45 млн | 0,4 % |
| Claude Haiku 5.5 | 11 352 | 94 244 | 113 тыс. | 0,2 % |
| Claude Fable 5.2, советник | 910 835 | 14 759 335 | — | сверх итога |

Советник — встроенный второй взгляд. Он каждый раз читает весь разговор заново, всего 47 раз, поэтому чтения у него так много.

| Модель | Где | Запусков | Всего токенов | из них написано | Минут |
|---|---|--:|--:|--:|--:|
| GPT-6.3 Astra | Codex | 12 | 1 476 881 | не разделено | 103 |
| Gemini 4 Neon | Antigravity | 6 | 501 214 | 171 771 | 21 |
| Gemini 4 Carbon | Antigravity | 5 | 583 125 | 264 006 | 42 |

Кеш здесь не включён. Эти числа можно сравнивать между собой, а с кешем Claude — нельзя.

## Время

| Проект | Когда | Главная модель | Помощники | Сколько помощников | Сообщений владельца |
|---|---|--:|--:|--:|--:|
| Эмулятор | 30.12 18:13–20:28 и 21:32–21:51, 31.12 05:45–06:41 | 1,7 ч | 3,1 ч | 11 | 33 |
| Съёмка с живой платы | 30.12 23:17 – 31.12 02:09 | 2,1 ч | 1,0 ч | 5 | 80 |
| Симулятор ноутбука | 31.12 02:09–19:33, с перерывами | 4,2 ч | 17,8 ч | 15 | 60 |
| Игра PROGAR | 31.12 08:32–11:47, правки 19:14–19:27 | 2,0 ч | 0,5 ч | 2 | 24 |

Время работы примерное: паузы длиннее пяти минут не считаются. Помощники работали одновременно, поэтому их часов больше, чем прошло на стене. Сообщения посчитаны вместе с нажатыми кнопками.

## Каждое задание помощников

Владелец давал идеи и повороты, паял, снимал записи, мерил и принимал все решения. Claude Opus 5.6 вёл работу: писал задания, читал результаты, запускал проверки и сводил всё вместе. Каждый ниже получал одно узкое задание.

### Симулятор ноутбука

| Модель Claude | Что сделал | Написано | Новое чтение | Минут |
|---|---|--:|--:|--:|
| Opus 5.6 | Первая рабочая версия симулятора и исправления после первых проверок. Самая большая работа помощника | 736 842 | 3 707 380 | 266 |
| Fable 5.2 | Идеи, восемь из них проверены запуском | 88 436 | 223 311 | 25 |
| Opus 5.6 | Питания платы: даташиты и логика | 81 351 | 1 228 545 | 21 |
| Opus 5.6 | Зарядник и питание процессора | 69 822 | 1 006 876 | 15 |
| Opus 5.6 | Цифровые микросхемы и протоколы | 87 961 | 974 166 | 20 |
| Fable 5.2 | Сверил модель с бордой, даташитами и записями: 15 находок | 142 035 | 1 012 833 | 35 |
| Fable 5.2 | Доказал, что симулятор пойдёт в браузере. Нашёл задержку 120–140 мс и сверил три записи: 14 096 строк из 14 098 | 350 493 | 1 510 768 | 162 |
| Opus 5.6 | Исправления после повторной проверки, 222 теста | 128 712 | 1 443 446 | 111 |
| Opus 5.6 | Двенадцать замеров и сверка по времени | 104 425 | 940 119 | 64 |
| Opus 5.6 | Связанные ползунки, замки, сырой журнал: замечание владельца | 130 305 | 1 079 314 | 107 |
| Fable 5.2 | Словарь английских терминов по даташитам | 115 841 | 406 759 | 29 |
| Opus 5.6 | Около 1 800 надписей страницы по-английски | 147 689 | 1 438 016 | 38 |
| Opus 5.6 | Новая страница, паспорт прошивки, два языка | 197 233 | 1 394 365 | 79 |
| Opus 5.6 | Версия прямо в браузере, без сервера | 107 927 | 840 881 | 89 |
| Sonnet 5.6 | Заметки об опытах на живой плате по-английски | 11 731 | 142 310 | 5 |

| Другие модели | Задание | Всего токенов | Минут |
|---|---|--:|--:|
| GPT-6.3 Astra | идеи | 12 498 | 1 |
| GPT-6.3 Astra | первая попытка сломать симулятор | 96 989 | 9 |
| GPT-6.3 Astra | проверка физики, 49 находок | 262 063 | 16 |
| GPT-6.3 Astra | поиск скрытой ветки 2,30 А | 163 282 | 10 |
| GPT-6.3 Astra | перепроверка, подложенные ошибки | 244 498 | 19 |
| GPT-6.3 Astra | видео с клавиатурой по кадрам | 107 905 | 9 |
| GPT-6.3 Astra | вычитка английского, 280 замечаний | 134 532 | 8 |
| Gemini 4 Neon | страница глазами новичка | 138 560 | 4,7 |
| Gemini 4 Neon | второй заход идей | 143 910 | 2,8 |
| Gemini 4 Neon | второе мнение о чистом образе прошивки | 24 424 | 1,1 |
| Gemini 4 Neon | голос на видео | 74 063 | 5,2 |
| Gemini 4 Carbon | идеи | 59 550 | 7,0 |
| Gemini 4 Carbon | второй заход идей, оценка целого | 148 894 | 4,1 |
| Gemini 4 Carbon | вторая вычитка английского | 200 668 | 13,8 |

### Съёмка с живой платы

| Модель Claude | Что сделал | Написано | Новое чтение | Минут |
|---|---|--:|--:|--:|
| Opus 5.6 | План съёмки: какие линии снимать и зачем | 38 068 | 255 801 | 11 |
| Opus 5.6 | Как показать живую плату | 42 646 | 219 608 | 10 |
| Opus 5.6 | Независимая сверка записи с предсказанием | 16 930 | 131 627 | 6 |
| Opus 5.6 | Страница по настоящим записям | 162 158 | 406 107 | 32 |
| Haiku 5.5 | Нашёл даташит зарядника | 11 352 | 94 244 | 1 |

## Как шла работа

1. **Соревнование.** Три модели независимо написали эмулятор, четвёртая, свежая, сравнила. Расхождения показали, где придумано окружение.
2. **Предсказание раньше замера.** Ответ записывали до съёмки, до скачивания BIOS и до видео. На плате сошлось 15 обращений из 15; на незнакомом BIOS — 5 трудных вопросов из 5 и 8 общих из 12; на клавиатуре — 23 клавиши из 23. Стрелка вниз, проверенная отдельно, не сошлась.
3. **Проверяет не тот, кто писал.** Один находит, другой исправляет, третий пробует сломать снова.
4. **Ошибки остаются на виду.** Две строки из 14 098 не объяснены, и так и написано.

## Что не посчитано

- Разговоры владельца с моделями вне этих сессий, в том числе тот, где родилась идея игры.
- Несколько вызовов, которые оборвались или вернулись пустыми: их токенов в журналах нет.
- Всё после 19:33 31 декабря.
- Граница между съёмкой и симулятором проведена по времени, 02:09, поэтому она примерная.
