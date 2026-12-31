# For AI agents (and people who like short instructions)

An interactive simulator of a laptop motherboard, ASUS X415EA. The real firmware of its embedded controller (EC, ITE IT5125E, NDS32 core)
runs instruction by instruction. The battery, charger, power rails, chipset, keyboard and fan around it are a model that a person can touch from a web page.
Python 3.10+, no packages. The firmware is not included: the user brings a BIOS file or a chip dump.

По-русски: это инструкция для ИИ-агента. Откройте папку проекта в Claude Code, Codex или другом агенте и опишите задачу обычными словами,
например «впиши мои замеры» или «добавь прошивку такой-то платы». Отвечайте человеку на его языке.

## Start here

```
python run.py --open --firmware FILE        the page, http://127.0.0.1:8810
python -m tests.quick FILE                  every test on all processors, one to several minutes; several files are allowed
python check.py FILE                        ten short experiments against recordings from the real board
python check.py FILE --full                 three whole recordings, line by line, one or two minutes
```

`FILE` is a BIOS zip from the ASUS X415EA page or a dump of a chip. BIOS 300 and 305 hold X415EA.307, the native firmware most of the work was done with.
If you have no file, ask the person for one. `python -m tests.quick` runs without it too, but skips every test that needs firmware: say so in your report.

## Where things are

| Place | What it does |
|---|---|
| `ec_emulator/` | the chip: processor core, peripherals, bus, known builds. A copy from [ite-ec-emulator](https://github.com/Rom1ko315/ite-ec-emulator), changes listed in `THIRD-PARTY.md` |
| `x415sim/core/sim.py` | the simulator object: actions and time in, JSON-ready state out |
| `x415sim/core/actions.py` | the one gate: every action from a person, a file or a link is checked here first |
| `x415sim/core/board.py` | the board around the controller |
| `x415sim/core/power.py` | adapter, switches, system rail, currents; solved once per tick |
| `x415sim/core/rails.py` | supplies, "power good" signals, the multimeter |
| `x415sim/core/battery.py`, `keyboard.py`, `wiring.py`, `windows.py` | the battery; the key matrix; cut and shorted lines; what Windows is told |
| `x415sim/core/links.py` | values that pull each other, and the locks |
| `x415sim/core/evidence.py`, `timeline.py`, `recordings.json` | the comparison with the real board |
| `x415sim/core/passport.py`, `lab.py`, `images.py` | finding, trying, describing and comparing firmware images |
| `x415sim/core/api.py`, `work.py`, `pace.py` | questions and answers without HTTP; long work; the pace of the clock |
| `x415sim/server.py` | HTTP on 127.0.0.1 around that layer |
| `x415sim/browser.py`, `web/worker.js`, `web/site.js`, `tools/build_site.py` | the version that runs inside a browser, without a server |
| `.github/workflows/pages.yml` | after a push to `main`: the tests that need no firmware, then the site on [GitHub Pages](https://rom1ko315.github.io/interactive-laptop-board-simulator/) |
| `x415sim/web/` | the page. Only `site.js`, `worker.js` and `old.js` belong to the browser version alone |
| `x415sim/board_values.json` | numbers of this board: expected, measured, date, origin |
| `x415sim/strings_*.json`, `signals_*.json`, `board_words_*.json` | every word on the page, English and Russian |
| `tests/invariants.py` | laws that no combination of faults may break |

## Rules

1. **The firmware decides.** Charge current, order of the rails, key codes, waiting and giving up come out of the running code. Never write an expected answer into the model.
   A wrong answer means that the board around the firmware is modelled wrongly.
2. **Every number has a source:** measured, recorded, datasheet, boardview, calculated or expected. Do not raise the status of a number without new evidence, and do not invent one.
   If something is unknown, the page says that it is unknown.
3. **The same run gives the same bytes.** No clock, randomness, threads, files or network in `x415sim/core/`. Everything that changes a run goes through an action, so a saved file or a link repeats it.
4. **The core speaks codes and numbers, the page speaks words.** A new word goes into both languages under the same key. Changing the language must not change a run.
5. **A lying sensor and a real change are two different things.** A closed lock holds its number whatever the rest says. On a meter (both shunt sensors, the battery gauge) that makes the reading lie:
   the real current behind it must not follow the lie. The three kinds of rows are described at the top of `x415sim/core/links.py`.
6. **Do not weaken a test, a law or the comparison to make it pass.** Fix the cause, or tell the person what does not agree. Lines that do not agree stay visible.
7. **Nothing that belongs to others and nothing private.** No firmware, BIOS files, schematics, board files or reference designators of parts; no serial numbers, user names or paths.
   Recordings of a real battery carry its serial number and date: replace them before adding a recording.
8. **The real board belongs to the person.** Do not write to a chip, and do not propose an experiment on a live board before reading `docs/hardware_checks.md`. A model is not a proof that an experiment is safe.

## Common tasks

**Put in your own measurements.** Write the number into `measured` and the day into `date` in `x415sim/board_values.json`, then restart. No code changes.
This file is the calibration of a healthy board: a zero or a strange voltage is a fault, create it on the page instead. A set that contradicts itself is refused with an explanation.

**Try another firmware.** Drop it on the page and read its passport. The page says whether it runs and which tables were not found. An unknown build is searched by landmarks in the code.
Never run an image with the addresses of another one: it does not crash, it gives believable wrong answers.

**Add a build of this family.** Find its addresses, add the SHA-256 fingerprint and the addresses to `OTHER_BOARDS` in `ec_emulator/versions.py`, and check every address by running, not only by likeness.
How to find an address by hand is described in [AGENTS.md of the emulator](https://github.com/Rom1ko315/ite-ec-emulator/blob/main/AGENTS.md). Put only the fingerprint into the repository, never the image.

**Teach it another board.** This is a large task: the pins of the controller, the charger and its divider, the order of the rails and the keyboard all change.
Begin with what the firmware waits for and what it says on the bus; get one recording or a few measurements from the real board before believing the result. Tell the person about the size of the work first.

**Change the physics.** Find the page of the datasheet or the measurement first. Write a test that fails, then the change, then run the tests and `check.py --full`.

**Change the page.** Look at it in both languages, with a firmware loaded and without one. The browser version uses the same files, so do not put the address of the server into them.

## Before you say "done"

1. `python -m tests.quick FILE` with X415EA.307, and with a second build if the person has one: no failures. Name the skipped tests.
2. `python check.py FILE --full` if anything outside the page changed. With X515EAU.204, the firmware that was in the chip when the recordings were made, the reference is
   14,096 of 14,098 lines with recorded answers and 14,089 with our own model. Other builds differ from the recordings, and that is correct.
3. After a change in faults, power or rails: `python -m tests.full 8`, all pairs of faults, tens of minutes.
4. After a change in the page or in the files it loads: build the site with `tools/build_site.py` into a folder outside the project and open it.
5. Tell the person what you did not check.

## Known gaps

- The recordings were made with a foreign firmware, X515EAU.204. There is no recording with the native one yet.
- Two recorded lines, `02=00E4` written to the battery after reset, are not explained.
- ACOK measured 4.65 V where 6 V was expected, and ILIM 1.38 V instead of 1.18 V. The causes are unknown, so the page shows both numbers.
- The battery curve is fitted between 14 and 45 % charge. The rest is assumed.
- The heat of the processor is a rough model: it throttles at 100 °C and trips at 130 °C, but how fast it warms up is assumed.
- The browser version was not checked in Safari or on a phone.
