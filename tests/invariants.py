"""What must hold on any board, whole or broken, at any moment. Used by test_invariants.py and by full.py.

``cases`` lists single troubles, ``violations`` looks at one moment of one run and names every law that is broken.
"""
import copy

from x415sim.core import power, rails
from x415sim.core.battery import RESISTANCE, open_circuit
from x415sim.core.links import SENSORS
from x415sim.core.rails import CHIPSET, NEEDS, PULLED

SOURCE = {'3VS': '3VA_DSW', '5VS': '5VSUS', '1V8S': '1V8SUS', '3VSUS': '3VA_DSW'}       # behind a plain switch


def put(**values):
    return {'do': 'set', 'values': values}


def cases():
    """-> {name: actions}. Every way to break one thing, and the ends of the values a person can set."""
    out = {f'rail {part} {kind}': [{'do': 'fault', 'part': part, 'kind': kind}] for part, kinds in rails.FAULTS.items() for kind in kinds}
    out.update({f'input {fault}': [put(input_fault=fault)] for fault in power.FAULTS[1:]})
    for name, values in {
            'no adapter': dict(adapter=False), 'no battery': dict(battery='none'), 'silent': dict(battery='silent'), 'nothing': dict(adapter=False, battery='none'),
            '15 V': dict(source_volts=15.0), '17.4 V': dict(source_volts=17.4), '27 V': dict(source_volts=27.0), '3 V': dict(source_volts=3.0),
            'weak adapter': dict(source_manual=True, source_watts=10.0), '60 W': dict(cpu_watts=55.0), '100 W': dict(cpu_watts=95.0),
            '250 W': dict(cpu_watts=150.0, rest_watts=100.0), '250 W unguarded': dict(cpu_watts=150.0, rest_watts=100.0, battery_guard=False),
            'charge 0': dict(charge=0.0), 'charge 100': dict(charge=100.0), '0 V': dict(volts_manual=True, volts=0), '0 V unguarded': dict(volts_manual=True, volts=0, battery_guard=False),
            '3 V pack': dict(volts_manual=True, volts=3000, battery_guard=False), 'low cell': dict(cells_manual=True, cell1=2700), 'high cell': dict(cells_manual=True, cell1=4450),
            'heavy help': dict(cpu_watts=110.0, shunt_bat_r=1.0), 'heavy help 2': dict(cpu_watts=145.0, shunt_bat_r=1.0, shunt_in_r=5.0),
            'punctured at 8.2 V': dict(input_fault='switch_short', source_volts=8.2), 'punctured at 15 V': dict(input_fault='switch_short', source_volts=15.0),
            'hot pack': dict(battery_temp=65), 'sensor lies': dict(shunt_in_manual=True, shunt_in=6000), 'charger gives 6 A': dict(charge_manual=True, charge_current=6000),
            'gauge lies': dict(gauge_manual=True, gauge=-20000), 'shunt 1': dict(shunt_in_r=1.0), 'hot board': dict(board_temp=90), 'thermal stuck': dict(thermal_out='stuck')}.items():
        out[name] = [put(**values)]
    def move(name, value):
        return {'do': 'move', 'name': name, 'value': value}

    def lock(name):
        return {'do': 'lock', 'name': name, 'on': True}
    out.update({
        'moved to 7.2 V': [move('volts', 7200)], 'moved to 5 V': [move('volts', 5000)], 'moved to 9.3 V': [move('volts', 9300)], 'moved cell 3.1 V': [move('cell1', 3100)],
        'moved cell 4.35 V': [move('cell2', 4350)], 'moved charge': [move('charge', 3)], 'locked volts, other charge': [lock('volts'), move('charge', 96)],
        'locked cells, other charge': [lock('cell1'), move('cell2', 3300), move('charge', 12)], 'locked per cent': [lock('charge'), move('charge', 88), move('volts', 7000)],
        'held at 2 A': [move('charge_current', 2000)], 'locked sensors, other shunts': [lock('shunt_in'), lock('shunt_bat'), move('shunt_in_r', 5), move('shunt_bat_r', 25)],
        'locked gauge, no adapter': [lock('gauge'), put(adapter=False)], 'locked wishes': [move('ask_current', 900)], 'moved heat': [move('cpu_watts', 40), move('cpu_temp', 97)]})
    for line in ('I1', 'I2', 'I3', 'I4'):
        out[f'{line} gnd'] = [{'do': 'wire', 'line': line, 'short': 'gnd'}]
        out[f'{line} vcc'] = [{'do': 'wire', 'line': line, 'short': 'vcc'}]
    for line in ('I1', 'I2'):
        out[f'{line} next'] = [{'do': 'wire', 'line': line, 'short': 'next'}]
    for line in ('I1', 'I2', 'I3', 'I4'):
        out[f'{line} one'] = [{'do': 'wire', 'line': line, 'mode': 'one'}]
    for short in ('gnd', 'vcc'):
        out[f'B0 {short}'] = [{'do': 'wire', 'line': 'B0', 'short': short}]
    for line in ('E0', 'E2', 'E3', 'E4', 'E5', 'H3', 'H5', 'H6'):
        out[f'{line} cut'] = [{'do': 'wire', 'line': line, 'cut': 'pin'}]
        out[f'{line} gnd'] = [{'do': 'wire', 'line': line, 'short': 'gnd'}]
    return out


def ordered_since(sim, moment):
    """Has the firmware given the charger another order after ``moment``? The battery renews its numbers only twice a second."""
    fresh = [(sim.offset + t.time, t.address, t.is_read) for t in sim.board.smbus.log] if sim.board else []       # not on the lists yet
    return any(e['t'] >= moment and e['kind'] == 'W' for e in sim.streams['charger']) or any(at >= moment and address == 0x09 and not read for at, address, read in fresh)


def violations(sim, settled=0.0, whole=False):
    """``settled``: seconds since the last change; ``whole``: nothing is broken now, so everything must be as it should."""
    out, state, flow, battery = [], sim.state(), sim.power.flow, sim.battery
    shown, points, b = state['power'], state['rails']['points'], sim.board
    now = {n: p[0] for n, p in points.items()}
    pins = {n: p[0] for n, p in shown['pins'].items()}
    on = set(state['rails']['on'])

    def law(name, holds):
        if not holds:
            out.append(name)
    carried = battery.at(flow.battery) * flow.battery / 1e6
    given = flow.input * flow.bus / 1000
    through = carried / power.EFFICIENCY if carried > 0 else carried * power.EFFICIENCY if flow.path == 'adapter' else carried
    law('the answer is steady', shown['steady'])
    again, r = copy.copy(sim.power), dict(sim.charger.registers)
    again.update(sim.now, battery.at(0) / 1000 if battery.gives else 0.0, r)
    law('asked twice, answered the same', all(x == y or isinstance(x, float) and abs(x - y) < 1e-6
                                              for x, y in zip(again.solve(sim.now, sim.consumption, battery, r), flow)))
    law('watts in = watts out', abs(given - through - (sim.consumption if flow.path else 0.0)) < 0.05)
    law('one battery current', battery.current == flow.battery and state['battery']['milliamps'] == shown['battery'])
    law('no battery, no current', battery.connected or flow.battery == 0)
    law('a pack that lets go gives nothing', battery.gives or flow.battery >= 0)
    law('a protection has its reason', not {'high', 'hot'} & battery.guards or max(battery.cells) > 4300 or sim.cfg['battery_temp'] > 55
        or settled < 0.03 or sim.now - sim.turned < 0.05)       # it lets go at the beginning of the next moment
    law('either charge or help', not (state['charger']['charging'] and shown['helping']))
    law('charge needs the adapter', flow.battery <= 0 or flow.path == 'adapter')
    law('help needs the adapter', not shown['helping'] or flow.path == 'adapter' and flow.battery < 0)
    law('closed input, no current', flow.path == 'adapter' or shown['input'] == 0 or sim.cfg['input_fault'] == 'switch_short')
    law('a full pack takes nothing', not battery.full or flow.battery <= 0 or sim.cfg['charge_manual'])
    law('volts on a shunt = current * its own ohms', abs(shown['drop_input'] - flow.input * sim.cfg['shunt_in_r'] / 1000) < 0.06
        and abs(shown['drop_battery'] - flow.battery * sim.cfg['shunt_bat_r'] / 1000) < 0.06)
    law('two cells are the whole', sum(battery.cells) == battery.millivolts or sim.cfg['cells_manual'] and abs(sum(battery.cells) - battery.millivolts) < 1)
    free = not (sim.cfg['volts_manual'] or sim.cfg['cells_manual'])
    law('volts, charge and current are one', not free or abs(battery.millivolts - max(0, 1000 * open_circuit(battery.level) + RESISTANCE * flow.battery)) < 1)
    for name, (shown_now, shut, _) in state['own']['rows'].items():
        held = sim.cfg[name if name != 'charge' else 'percent'] if shut else None
        if shut and name not in ('ask_current', 'ask_voltage') and name not in SENSORS:
            law(f'locked {name} stands still', abs(shown_now - held) < 0.01 or name == 'gauge' and settled < 0.6)
    law('never below zero volts', battery.millivolts >= 0 and flow.bus >= 0 and min(battery.cells) >= 0)

    law('alive only on enough volts', not sim.fed or flow.path and flow.bus >= power.HOLD)
    law('nobody lives on nothing', sim.fed or not b and not on and not state['running'] and not state['asleep'] and state['divider']['volts'] == 0)
    law('fan runs on +5VS', '5VS' in on or not state['fan_real'])
    law('sensor is behind +5VS', '5VS' in on or not b or (0, 0x48) not in b.smbus.devices)
    law('light needs its supply', not state['leds']['light'] or b.at_board('E0') and sim.fed)
    law('no request without +5VS', '5VS' in on or not shown['throttle'])

    law('battery switch', (pins['BATDRV'] != 'closed') == (flow.path == 'battery' and sim.power.chip))
    law('the chip needs its volts', sim.power.chip == (pins['VCC'] >= power.UVLO) or abs(pins['VCC'] - power.UVLO) < 2e-3)
    law('input switch', not isinstance(pins['ACDRV'], (int, float)) or flow.path == 'adapter')
    law('an open gate is 6 V above its source', (not isinstance(pins['ACDRV'], (int, float)) or abs(pins['ACDRV'] - pins['INPUT'] - 6) < 2e-3)
        and (pins['BATDRV'] == 'closed' or abs(pins['BATDRV'] - pins['BUS'] - 6) < 2e-3))
    law('AC_IN is the wire B0', pins['AC_IN'] == (3.3 if sim.fed and (b.net('B0') if b else pins['AC_IN']) else 0))
    law('ILIM lives on +3VA', (pins['ILIM'] > 0) == (sim.fed and sim.cfg['input_fault'] != 'ilim_open'))
    law('ACOK is pulled to REGN', pins['REGN'] is None or pins['ACOK'] <= pins['REGN'])
    law('volts are only lost on the way', pins['INPUT'] <= shown['volts'] + 1e-3 and (flow.path != 'adapter' or pins['BUS'] <= pins['INPUT']))
    law('a closed input loses nothing', pins['INPUT'] == round(shown['volts'], 3) or sim.power.open)
    law('bus is not above its sources', pins['BUS'] <= max(shown['volts'], battery.at(0) / 1000) + 1e-3)

    for name in NEEDS:
        if now[name] is not None:
            law(f'{name}: volts as it is', (name in on) == (now[name][0] > 0))
    for name, source in SOURCE.items():
        law(f'{name} not above {source}', now[name][1] <= now[source][1] + 1e-9)
    for name in PULLED:                         # lines soldered together have all their pull-ups
        pull = max(now[PULLED[n]][1] for n in state['rails']['wires'].get(name, (name,)))
        law(f'{name} not above its pull', state['rails']['shorts'].get(name) in ('vcc', 'one') or now[name] is None or now[name][1] <= pull + 1e-9)
    if b:
        for line in ('I1', 'I2', 'I3', 'I4'):
            w = sim.wiring.get(line)
            if w['cut'] is None:
                level = b.inputs.get((8, int(line[1])), 1)
                law(f'{line}: one level at both ends', level == b.net(line) and (now[line] is None or (now[line][1] > 1) == bool(level)))
            if w['cut'] is None:
                for other in sim.wiring.group(line):
                    law(f'{line} and {other} are one wire', sim.wiring.get(other)['cut'] or b.net(line) == b.net(other) and now[line] == now[other])
        for name, (pin, diodes) in CHIPSET.items():
            law(f'{name}: chipset sees what the meter shows', (now[name][0] > 1) == bool(b.at_board(pin) == 1 and all(b.net(d) if d[0] == 'I' else d in on for d in diodes)))
        # H6 alone going away while the laptop runs is an open question, so it is not a law here
        law('reset released only with RSMRST# and PWROK', not b.reset_line or b.chip['rsmrst'] and b.chip['pwrok'])
        law('reset needs RSMRST#', not b.reset_line or now['RSMRST'][0] > 1)
    law('works = reset, memory, core', not state['works'] or state['running'] and {'1V2', '2V5', 'VTT', 'CORE'} <= on)
    law('picture needs a computer and light', not state['picture'] or state['works'] and state['leds']['light'])
    law('Windows needs a computer', state['windows']['state'] != 'on' or state['works'])
    law('no memory, no computer', not state['running'] or not state['works'] or state['memory'])
    law('a button that was let go is let go', sim.button_down or sim.button_due is not None or not b or b.source.get('B3', 1) == 1)
    law('nothing is overdue', sim.opened < sim.ticks or all(due > sim.ticks for due in sim.releases.values()))

    chip, r = sim.charger.holds(), battery.device.registers
    if sim.power.chip:
        law('37 tells about the help', bool(chip[0x37] & 2) == shown['helping'])
        law('37 tells about the adapter', bool(chip[0x37] & 0x800) == sim.power.acok)
    told = r[0x0A] - 65536 if r[0x0A] > 32767 else r[0x0A]
    if settled > 1.0 and not sim.cfg['gauge_manual'] and battery.connected:
        law('the battery tells its direction', told * flow.battery >= 0 or abs(flow.battery) < 30)
        law('the battery tells its volts', abs(r[0x09] - battery.millivolts) < 60 or ordered_since(sim, sim.filled[-1]))
    page, ages = state['windows']['page'], state['windows']['ages']
    seen = page['current'] - 65536 if page and page['current'] > 32767 else page.get('current')
    if page and page['plugged'] & 2:
        law('a wrong direction is never called new', ages['current'][1] or sim.cfg['gauge_manual'] or seen * flow.battery >= 0 or abs(flow.battery) < 50)
        for name, cell in (('left', 0x0F), ('full', 0x10), ('design', 0x18)):
            law(f'Windows has "{name}" of the battery or says it is old', ages[name][1] or abs(page[name] - r[cell]) <= 60)
        law('every number was given by the battery', sim.cfg['battery'] != 'ok' or settled < 6 or None not in [age for age, _ in ages.values()])
    if page and settled > 6.0 and page['plugged'] & 2:
        law('Windows sees the direction or says it is old', ages['current'][1] or sim.cfg['gauge_manual'] or seen * flow.battery >= 0 or abs(flow.battery) < 50)
        law('Windows sees the volts or says they are old', ages['volts'][1] or abs(page['volts'] - battery.millivolts) < 80)
        law('a silent battery makes old numbers', sim.cfg['battery'] == 'ok' or all(old for n, (_, old) in ages.items() if n not in ('full', 'design')))
    if whole:
        for name, (is_now, should) in points.items():
            law(f'whole board: {name}', is_now == should)
        for name, (is_now, should) in shown['pins'].items():
            law(f'whole board: {name}', is_now == should or isinstance(is_now, float) and isinstance(should, float) and abs(is_now - should) < 0.03)
    return out
