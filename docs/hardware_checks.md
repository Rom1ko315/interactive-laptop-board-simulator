<a id="en"></a>

# Which of these you can repeat on a real board

**🇬🇧 English** · [🇷🇺 Русский](#ru)

The tests in the first table have not been done on a board yet, except where noted. Some points from the second were measured on 31 December 2026, results at the end.
Procedure: write down what you expect first, then do it.

**Rules.** Signal lines with a pull-up only, through a resistor to ground. Do not touch power rails, 19 V, the battery, inductors or rail
enable signals. Do not pull an EC output to ground: driver contention can burn out the pin.
Attach hook clips and wires with no adapter and no battery.
**After it has been without the battery, the board powers on by itself as soon as the adapter is connected**, it does not wait for the button: there is no coin cell, so CMOS is cleared. With the battery kept in place and CMOS intact it waits for the button. Count on the first case: fit the resistor before connecting the adapter, and assume that the S0 rails are already up.

**How to make sure the line has a pull-up and is not an output.** With an ohmmeter, unpowered: the resistance from the line to its supply rail must equal
the pull-up resistor. A voltage reading alone is not enough: `ALL_SYSTEM_PWRGD` is pulled up to +3VS, and until +3VS is up it sits at a true zero.

**Check the test itself.** Measure the line with the resistor connected. Above 0.8 V the chips do not see a zero yet, and the test does not count.

| Test | How to do it reversibly | What the model expects | What you risk |
|---|---|---|---|
| Battery not responding | disconnect the battery data line; or wait for a “sleeping” battery | the firmware polls it every 5 ms, the charger gets `14=0100`, `15=20D0`. **A capture of this already exists: 31 December 2026, the words matched** | almost nothing |
| Pull SDA to ground | 1 kΩ from the data line to ground, laptop off. Against the 4.7 kΩ pull-up this gives about 0.58 V: measure it | no bus traffic at all, yet the laptop turns on | no charge control during the test: do it without the battery |
| Pull SCL to ground | the same with the clock line | the same | the same |
| No ALL_SYSTEM_PWRGD | **100 Ω** from this line to ground, before connecting the adapter and the battery. With 1 kΩ you would get 0.3 V, and the enable threshold of a related CPU regulator is 0.4 V: no margin. Check with an ohmmeter first: there must be 10 kΩ to +3VS | the rails come up, the bus is silent, sensor 0x90 does not appear, the screen is black | the rails are up while the CPU is stalled: hold it for seconds only |
| No 3VSUS_PWRGD | 1 kΩ from this line to ground, before connecting the adapter | nine start-up words, then silence; `PM_RSMRST#` stays low | almost nothing |
| Lid | a magnet on the lid sensor | `LCD_BACKOFF#` goes low, the backlight turns off, the laptop keeps running | nothing |
| Hold the power button | hold it until the laptop turns off | the PCH turns the laptop off at about 4 s; if it does not respond, the firmware does it itself at 12 s (except builds 308 and 309). If you keep holding: at 13–28 s the board resets the EC by itself | loss of unsaved data; after a long hold the clock and BIOS settings are reset |
| CPU does not report its temperature | there is no safe way, **do not do it** | after 30 s the fan goes to full speed, after 256 s the laptop turns itself off | overheating |
| Button right after applying power | connect the adapter and press the button within the first half second; analyzer capture on `PM_RSMRST#` and `SUSB_EC#` | the firmware ignores a press earlier than 0.65 s. Start the laptop once beforehand and leave the battery connected: with CMOS cleared the board powers on by itself, and without a capture the test tells you nothing | nothing |
| Open keyboard row | tape over one contact of the flex cable, unpowered | all keys in the row are dead, the rest work | tearing the flex cable |
| Different board power rating | a potentiometer in place of the bottom resistor, without the battery. Without the battery CMOS is cleared, so the laptop will power on by itself from the adapter: stay in the BIOS setup and keep the load low | `3F` changes from `0800` to `0C00` at code 478; this also tells us the ADC full scale: a change at 1.40 V means 3.0 V, at 1.54 it means 3.3 | a limit set too high will overload the adapter under load: refit the resistor before normal use |

## What to measure and where to record it

Numbers tagged “expected” (not measured yet) are in `x415sim/board_values.json`. This is the calibration of a **known-good** board. Once you have measured one, enter
`measured` and `date` and restart: the model will use your measurement, and the expected value and the difference stay next to it. Use a decimal point: 2.59.
The program will not accept zero or a number that conflicts with its neighbors, and it will say why: that is a fault, so reproduce it on the simulator page
instead of entering it here. These numbers do not change the validation against the captures: during the capture session the board found the adapter valid.

The black probe always goes to ground. “No battery” means: adapter connected, **no battery**. The laptop will power on by itself, which is normal, because CMOS is cleared without the battery: the measurements at the end were taken that way.

| What | When | Where to probe | Expected |
|---|---|---|---|
| ACDET | no battery | the 0.1 µF capacitor by the divider, the terminal that is not ground. Ground, ACOK and IADP are nearby, all low voltage | 2.585 V with 19.0 V at the input, from 2.54 to 2.63; record the input too: ACDET is 0.1361 of it. Measured 2.626 with 19.43 at the input. 1.90–1.95: the input over-temperature sensor has tripped; about 1.64–1.7: the system rail is shorted; 0.65: the jack-detect contact is not closed |
| ACOK | no battery | the 100 kΩ ACOK pull-up, **the end on the ACOK side**. Not at the test point: the gate of the input FETs, at 25 V, is 0.8 mm from it | calculated about 6 V (5.7–6.3), **a known-good board read 4.65** |
| REGN | — | **do not measure it separately.** The EC 3.3 V supply is 1.3 mm from its pad: a probe that slips will put 6 V onto it | Measured 6.00 at the pull-up resistor. ACOK at 4–6 V already proves that REGN is there: ACOK is pulled up to it |
| `AC_IN_OC#` | no battery | the test point of this line, nothing else nearby | 0 V |
| ACOK and `AC_IN_OC#` without the adapter | no adapter, **battery present** | the same points | ACOK 0, `AC_IN_OC#` 3.3 V. With no adapter and no battery both read zero: there is nothing to pull them up |
| ILIM | **only without the battery**: the battery circuit is next to it, and the pin tolerates up to 7 V | the 100 kΩ bottom resistor of the divider, its top end | calculated 1.18 V, **a known-good board read 1.38**. Zero means no charging, even though everything else is normal |
| Rating input of the EC | no battery | the midpoint of the 100 and 56 kΩ divider, everything nearby is low voltage | 1.18 V if the divider supply is 3.3 V: record that too, at the top end of the 100 kΩ resistor. This number does not depend on the ADC full scale |
| Sensor over-temperature output | no battery | the pull-up of the sensor output, the end on the sensor side | 3.3 V |
| EC reset | no battery | the 100 kΩ reset pull-up, the end on the reset side. If the probe slips to ground, the EC restarts and the laptop turns off: measure in the BIOS setup, not while the disk is in use | 3.3 V |
| ALL_SYSTEM_PWRGD | laptop on, 2 seconds have passed | the common pin of the dual diode whose other two pins carry the SUS rail power good signals. Not at the pull-up resistor: it is too small | 3.36 V. 0.2–0.4 V: a diode is holding the line low, measure the six signals behind the diodes. Exactly 0: +3VS is missing, the pull-up is open or the line is shorted to ground: check them one by one |
| +1.2V | laptop on | the inductor of this rail, **the terminal on the capacitor side**. The other terminal is the switch node, do not touch it | 1.21–1.25 V |
| Power good diode | no adapter and no battery, diode test | red on the common pin of the `ALL_SYSTEM_PWRGD` diode, black on `1.2V_PWRGD`; then the other way round | 0.18–0.35 V, open the other way round. The diode drop is from memory, not checked against a datasheet |
| Input and charge sense resistors | unpowered and no battery | the sense resistor itself | 10 mΩ. A multimeter cannot measure it: check the marking on the package, or the voltage drop at a known current |

**Do not put a probe on feedback pins:** if it slips to ground, the converter output will jump up. Do not probe the feedback divider
resistors either: their other end is right next to it. Measure on nearby components, not on the charger pins and not in connectors.

Add each result here, even if it did not match: date, what you did, what you expected, what you got.

## What was measured

31 December 2026, multimeter. Adapter connected, **no battery**, the laptop powered on by itself from the adapter, onboard memory only. Adapter current not measured.

| What | Expected | Got | What it means |
|---|---|---|---|
| DC jack, charger input, system rail after the input FETs | 19.0 V everywhere | 19.66, 19.43 and 19.35 V | 0.31 V is lost from the jack to the rail. The model subtracts it at any current: this is an assumption, the current was not measured |
| ACDET | 0.1361 of the input | 2.626 V, which is 0.1352 | match, 0.7% difference |
| REGN | 6.0 V | 6.00 V | match |
| ACOK | 6.0 V | 4.65 V | **mismatch, cause unknown.** The adapter is still valid |
| ILIM | 1.18 V | 1.38 V, jumping to about 2.3 at startup | **mismatch, cause unknown.** Unpowered, it reads 54 kΩ to ground, which the 180 and 100 kΩ component values do not explain |
| +5VSUS, +3VA_DSW, +1.8VSUS, +1.2V | 5.08; 3.36; 1.81; 1.21–1.25 V | 5.16; 3.38; 1.81; 1.24 V | match |
| power good diode, diode test | 0.18–0.35 V | 0.23 V | polarity of the diode wired-AND confirmed |
| over-temperature sensor threshold resistor, unpowered | 10.5 kΩ | 10.26 kΩ | 100 °C threshold indirectly confirmed |

Not measured: `AC_IN_OC#`, `ALL_SYSTEM_PWRGD`, the rating divider, adapter current and any voltages with a battery.

---

<a id="ru"></a>

# 🇷🇺 Что из этого можно повторить на настоящей плате

[🇬🇧 English](#en) · **🇷🇺 Русский**

Опыты из первой таблицы на плате ещё не делали, кроме отмеченного. Часть точек из второй измерена 31.12.2026, итог в конце.
Порядок: записать, чего ждём, потом делать.

**Правила.** Только сигнальные линии с подтяжкой, через резистор на землю. Силовые линии, 19 В, батарею, дроссели и команды
включения питаний не трогать. Выход мультиконтроллера к земле не прижимать: спор двух выходов может сжечь ножку.
Крючки и провода ставить без блока и без батареи.
**Постояв без батареи, плата включается сама, как только вставлен блок**, кнопку ждать не будет: круглой батарейки нет, и CMOS сброшен. Если батарею не снимали и CMOS цел, она ждёт кнопку. Рассчитывать на первый случай: резистор ставить до подачи блока и считать, что рабочие питания уже есть.

**Как убедиться, что на линии подтяжка, а не выход.** Омметром без питания: от линии до своего питания должно быть столько, сколько
резистор подтяжки. Одного напряжения мало: у `ALL_SYSTEM_PWRGD` подтяжка идёт к +3VS, и пока +3VS не включено, на ней честный ноль.

**Проверить сам опыт.** Измерить линию с подключённым резистором. Выше 0,8 В микросхемы ещё не видят нуля, и опыт не считается.

| Опыт | Как сделать обратимо | Чего ждём по модели | Чем рискуем |
|---|---|---|---|
| Батарея не отвечает | отключить данные батареи; или дождаться «спящей» батареи | прошивка зовёт её каждые 5 мс, зарядник получает `14=0100`, `15=20D0`. **Такая запись уже есть: 31.12.2026, слова совпали** | почти ничем |
| Прижать SDA к земле | 1 кОм с линии данных на землю, ноутбук выключен. Против подтяжки 4,7 кОм выйдет около 0,58 В: измерить | обмена на шине нет вовсе, ноутбук при этом включается | на время опыта нет управления зарядом: делать без батареи |
| Прижать SCL к земле | то же с линией такта | то же | то же |
| Нет ALL_SYSTEM_PWRGD | **100 Ом** с этой линии на землю, до подачи блока и батареи. С 1 кОм выйдет 0,3 В, а порог включения питания процессора у родственной микросхемы 0,4 В: запаса нет. Сначала омметром: до +3VS должно быть 10 кОм | питания включились, на шине тишина, датчик 0x90 не появился, экран чёрный | питания включены, а процессор стоит: держать секунды |
| Нет 3VSUS_PWRGD | 1 кОм с этой линии на землю, до подачи блока | девять слов старта и тишина; `PM_RSMRST#` остаётся внизу | почти ничем |
| Крышка | магнит к датчику крышки | `LCD_BACKOFF#` падает, подсветка гаснет, ноутбук работает | ничем |
| Держать кнопку | держать, пока не выключится | чипсет выключает примерно на 4-й секунде; если он молчит, прошивка сама на 12-й (кроме сборок 308 и 309). Держать дальше: на 13–28-й секунде плата сбросит мультиконтроллер сама | потеря несохранённого; после долгого удержания собьются часы и настройки BIOS |
| Процессор не отвечает о температуре | безопасного способа нет, **не делать** | через 30 с вентилятор на полную, через 256 с ноутбук выключается сам | перегрев |
| Кнопка сразу после подачи питания | подать блок и нажать кнопку в первые полсекунды; запись анализатора на `PM_RSMRST#` и `SUSB_EC#` | нажатие раньше 0,65 с прошивка пропускает. Перед опытом один раз запустить ноутбук и батарею не отключать: со сброшенным CMOS плата включится сама, и без записи опыт ничего не скажет | ничем |
| Обрыв строки клавиатуры | заклеить один контакт шлейфа, без питания | молчат все клавиши строки, остальные работают | порвать шлейф |
| Другая мощность платы | потенциометр вместо нижнего резистора, без батареи. Без батареи CMOS сброшен, и от блока ноутбук включится сам: остаться в BIOS и не нагружать | `3F` меняется с `0800` на `0C00` на коде 478; заодно узнаем шкалу АЦП: переход на 1,40 В значит 3,0 В, на 1,54 — 3,3 | завышенный предел под нагрузкой перегрузит блок: вернуть резистор до обычной работы |

## Что измерить и куда записать

Числа с меткой «ожидаем, не мерили» лежат в `x415sim/board_values.json`. Это калибровка **исправной** платы. Замерили — впишите
`measured` и `date`, перезапустите: модель возьмёт замер, а рядом останутся ожидавшееся и разница. Дробь через точку: 2.59.
Ноль или число, которое спорит с соседними, программа не примет и скажет почему: это поломка, её надо повторить на странице,
а не вписывать сюда. Сверку с записями эти числа не меняют: при съёмке плата блок признала.

Чёрный щуп всегда на землю. «Без батареи» значит: блок подключён, **батареи нет**. Ноутбук при этом включится сам, это нормально, без батареи CMOS сброшен: так и сделаны замеры в конце.

| Что | Когда | Где встать щупом | Ждём |
|---|---|---|---|
| ACDET | без батареи | конденсатор 0,1 мкФ у делителя, вывод не на земле. Рядом земля, ACOK и IADP, всё низкое | 2,585 В при 19,0 В на входе, от 2,54 до 2,63; записать и сам вход: ACDET это 0,1361 от него. Намерили 2,626 при 19,43 на входе. 1,90–1,95 — сработал датчик нагрева, около 1,64–1,7 — замкнута силовая шина, 0,65 — не замкнут контакт разъёма |
| ACOK | без батареи | подтяжка ACOK 100 кОм, **конец со стороны ACOK**. Не на контрольной точке: у неё в 0,8 мм затвор входных ключей, 25 В | считали около 6 В (5,7–6,3), **на исправной плате вышло 4,65** |
| REGN | — | **отдельно не мерить.** В 1,3 мм от его площадки питание мультиконтроллера 3,3 В: соскочивший щуп подаст туда 6 В | Намерили 6,00 на резисторе подтяжки. ACOK 4–6 В уже доказывает, что REGN есть: он подтянут к нему |
| `AC_IN_OC#` | без батареи | контрольная точка этой линии, рядом ничего нет | 0 В |
| ACOK и `AC_IN_OC#` без блока | блока нет, **батарея есть** | те же точки | ACOK 0, `AC_IN_OC#` 3,3 В. Без блока и без батареи по нулям обе: подтягивать нечем |
| ILIM | **только без батареи**: рядом её цепь, а вывод терпит до 7 В | нижний резистор делителя 100 кОм, верхний его конец | считали 1,18 В, **на исправной плате вышло 1,38**. Ноль — заряда не будет, хотя всё остальное в норме |
| Вход мощности у мультиконтроллера | без батареи | средняя точка делителя 100 и 56 кОм, рядом всё низкое | 1,18 В, если питание делителя 3,3 В: записать и его, на верхнем конце резистора 100 кОм. От шкалы АЦП это число не зависит |
| Выход датчика «перегрев» | без батареи | подтяжка выхода датчика, конец со стороны датчика | 3,3 В |
| Сброс мультиконтроллера | без батареи | подтяжка сброса 100 кОм, конец со стороны сброса. Соскочит на землю — мультиконтроллер перезапустится и ноутбук погаснет: мерить в BIOS, а не при работе с диском | 3,3 В |
| ALL_SYSTEM_PWRGD | ноутбук включён, прошло 2 секунды | общий вывод сдвоенного диода, у которого на двух других готовности дежурных питаний. Не на резисторе подтяжки: он слишком мелкий | 3,36 В. 0,2–0,4 В — линию держит диод, мерить шесть сигналов за диодами. Ровно 0 — нет +3VS, оборвана подтяжка или линия замкнута на землю: проверить по очереди |
| +1.2V | ноутбук включён | дроссель этого питания, **вывод со стороны конденсаторов**. Второй вывод — узел ключей, не трогать | 1,21–1,25 В |
| Диод готовности | без блока и батареи, прозвонка диодов | красный на общий вывод диода `ALL_SYSTEM_PWRGD`, чёрный на `1.2V_PWRGD`; потом наоборот | 0,18–0,35 В, наоборот — обрыв. Падение на диоде взято по памяти, по даташиту не проверено |
| Шунты блока и батареи | без питания и без батареи | сам шунт | 10 мОм. Мультиметром не измерить: сверить надпись на корпусе или падение при известном токе |

**На выводы обратной связи щуп не ставить:** соскользнёт на землю, и выход преобразователя подскочит. Не ставить и на резисторы
делителя обратной связи: второй их конец рядом. Мерить на деталях рядом, не на выводах зарядника и не в разъёмах.

Результат, даже если не совпало, дописывать сюда же: дата, что сделали, что ждали, что вышло.

## Что намерили

31.12.2026, мультиметр. Блок подключён, **батареи нет**, ноутбук включился сам от блока, память только набортная. Ток от блока не измерен.

| Что | Ждали | Вышло | Что из этого следует |
|---|---|---|---|
| разъём блока, вход зарядника, силовая шина после ключей | 19,0 В везде | 19,66, 19,43 и 19,35 В | от разъёма до шины теряется 0,31 В. Модель отнимает их при любом токе: это допущение, ток не измерен |
| ACDET | 0,1361 от входа | 2,626 В, это 0,1352 | сошлось, разница 0,7 % |
| REGN | 6,0 В | 6,00 В | сошлось |
| ACOK | 6,0 В | 4,65 В | **не сошлось, причина не выяснена.** Блок при этом признан |
| ILIM | 1,18 В | 1,38 В, при старте подскок примерно до 2,3 | **не сошлось, причина не выяснена.** До земли без питания 54 кОм, номиналами 180 и 100 кОм это не объясняется |
| +5VSUS, +3VA_DSW, +1.8VSUS, +1.2V | 5,08; 3,36; 1,81; 1,21–1,25 В | 5,16; 3,38; 1,81; 1,24 В | сошлось |
| диод готовности, прозвонка | 0,18–0,35 В | 0,23 В | полярность сборки подтверждена |
| резистор порога аварийного датчика, без питания | 10,5 кОм | 10,26 кОм | порог 100 °C подтверждён косвенно |

Не измерено: `AC_IN_OC#`, `ALL_SYSTEM_PWRGD`, делитель мощности, ток блока и любые напряжения с батареей.
