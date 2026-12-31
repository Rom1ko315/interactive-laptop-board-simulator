"""Ready-made runs: options, then (second, action, caption code). The captions live in the strings.

The run 'byte' has no steps here: they depend on the loaded firmware and are made by first.py.
"""


def put(**values):
    return {'do': 'set', 'values': values}


POWER = {'do': 'power', 'seconds': 0.2}
KEYS = [(9.0 + 0.4 * i, {'do': 'key', 'name': k}, 'keys' if not i else None) for i, k in enumerate('GHTWO')]

# A caption of its own for some builds: code@version or code@model
BUILDS = ('keys@X415EA', 'held@X515EA.309', 'held@X415EA.308', 'held@X415EA.309')

SCENARIOS = {
    'byte': None,
    'dec31': dict(options=dict(charge=26, computer='windows'), length=42, steps=[
        (1.0, POWER, 'button'), (12.0, None, 'charging'), (18.0, put(adapter=False), 'unplug'), (24.0, None, 'on_battery'),
        (28.0, put(adapter=True), 'plug'), (32.0, None, 'back')]),
    'p41': dict(options=dict(charge=40.2, battery_speed=20), length=45, steps=[
        (1.0, POWER, 'button'), (8.0, None, 'climb'), (30.0, put(battery_speed=1), 'after41')]),
    'silent': dict(options=dict(battery='silent', computer='bios'), length=22, steps=[
        (1.0, POWER, 'silent_start'), (6.0, None, 'silent_wait'), (12.0, put(battery='ok', charge=14), 'silent_answer')]),
    'noboot': dict(options=dict(no_I2=True, charge=55), length=25, steps=[
        (2.0, POWER, 'no_i2'), (6.0, None, 'no_i2_stuck'), (12.0, put(no_I2=False), 'no_i2_fixed')]),
    'keys': dict(options=dict(charge=60, keyboard='14'), length=16, steps=[(1.0, POWER, 'button')] + KEYS),
    'hold': dict(options=dict(charge=60, chipset_silent=False), length=26, steps=[
        (1.0, POWER, 'button'), (5.0, put(chipset_silent=True), 'dead_chipset'), (6.0, {'do': 'power', 'seconds': 14}, 'hold'),
        (18.0, None, 'held')]),
    'nocpu': dict(options=dict(charge=60, cpu_silent=True), length=270, steps=[
        (1.0, POWER, 'button'), (4.0, None, 'nocpu'), (33.0, None, 'nocpu_fan'), (258.5, None, 'nocpu_off')]),
    'hot': dict(options=dict(charge=30, thermistors=True, thermistor_code=0x28), length=22, steps=[
        (1.0, None, 'hot'), (10.0, put(thermistor_code=0x80), 'cooled')]),
}
