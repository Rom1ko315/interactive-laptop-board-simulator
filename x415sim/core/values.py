"""Numbers of this board: what we expect and, when somebody has measured it, what it really is.

They live in one data file (board_values.json). A measured number wins over the expected one everywhere; nothing in the
code has to change for that.
"""
import hashlib
import json
import math

from .power import DROP

AROUND = 0.25                   # a measured voltage of a healthy board is no further from the expected one
# (this one, is never above that one, by more than V): what a passive switch or a resistor cannot do
NOT_ABOVE = (('v_3VSUS', 'v_3VA_DSW', 0.05), ('v_3VS', 'v_3VA_DSW', 0.05), ('v_5VS', 'v_5VSUS', 0.05), ('v_1V8S', 'v_1V8SUS', 0.05),
             ('acok', 'regn', 0.15), ('ilim', 'power_supply', 0.0))
WAY = (('charger_volts', 'adapter_volts'), ('bus_volts', 'charger_volts'))     # the same for volts measured along the way of the adapter


class BadValues(Exception):
    """These numbers cannot belong to a healthy board. args: which message, then what it is about."""


class Values:
    def __init__(self, data):
        self.items = data['values']
        for name, item in self.items.items():
            for field in ('expected', 'measured'):
                value = item.get(field)
                if value is None and field == 'measured':
                    continue
                if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value) \
                        or value <= 0:
                    raise BadValues('value', f"{item.get('name', name)} ({name}, {field})", repr(value))
            if item.get('measured') is not None and item['unit'] == 'V' and abs(item['measured'] / item['expected'] - 1) > AROUND:
                raise BadValues('far', item['name'], item['measured'], item['expected'])
        for name, source, gap in NOT_ABOVE:
            if self[name] > self[source] + gap:
                raise BadValues('above', self.items[name]['name'], self[name], self.items[source]['name'], self[source])
        for name, source in WAY:
            if self.measured(name, source) and self[name] > self[source]:
                raise BadValues('above', self.items[name]['name'], self[name], self.items[source]['name'], self[source])
        if self.acdet * self['adapter_volts'] < self['acdet_on']:
            raise BadValues('refused', round(self.acdet * self['adapter_volts'], 2), self['acdet_on'])

    def __getitem__(self, name):
        item = self.items[name]
        return item['expected'] if item.get('measured') is None else item['measured']

    def measured(self, *names):
        return all(self.items[name].get('measured') is not None for name in names)

    @property
    def fingerprint(self):
        """Of the numbers alone, without dates and notes. The same run on other numbers gives other volts, so a saved run carries it."""
        numbers = {name: [None if item.get(field) is None else float(item[field]) for field in ('expected', 'measured')] for name, item in self.items.items()}
        return hashlib.sha256(json.dumps(numbers, sort_keys=True).encode()).hexdigest()[:12]

    @property
    def losses(self):
        """V that a working board loses: (adapter -> charger, charger -> bus). Differences of measured volts, nothing else.

        The current of that moment was not measured, so there are no ohms here: the loss is taken as constant whenever the
        input is open, whatever flows. That is an assumption; with a small current the real one is probably smaller.
        """
        return tuple(self[source] - self[name] if self.measured(name, source) else 0.0 for name, source in WAY)

    @property
    def acdet(self):
        """Volts at ACDET for one volt at the input of the charger: the measured pair if there is one, otherwise the two resistors."""
        if self.measured('acdet_volts'):
            return self['acdet_volts'] / self['charger_volts' if self.measured('charger_volts') else 'adapter_volts']
        return self['acdet_bottom'] / (self['acdet_top'] + self['acdet_bottom'])

    @property
    def adapter_edges(self):
        """V at the adapter: (taken, lost, over-voltage, back). The last two are compared behind the diode.

        A closed input is taken and comes back, an open one is lost or has too much: then a part of the volts stays on the way.
        """
        way = self.losses[0]
        return self['acdet_on'] / self.acdet, self['acdet_off'] / self.acdet + way, self['vcc_high'] + DROP + way, self['vcc_back'] + DROP

    def adc(self, volts):
        """Code of a voltage at an analogue input. The scale is not the supply: 3.0 V, not 3.3."""
        return min(1023, max(0, round(1023 * volts / self['adc_scale'])))

    @property
    def power_gain(self):
        """How far the voltage at the power input is from what the two resistors promise."""
        if not self.measured('power_volts'):
            return 1.0
        return self['power_volts'] / self['power_supply'] / (self['power_bottom'] / (self['power_top'] + self['power_bottom']))

    @property
    def defaults(self):
        """Options of a fresh board that come from here."""
        return dict(r_top=float(self['power_top']), r_bottom=float(self['power_bottom']), source_volts=float(self['adapter_volts']),
                    shunt_in_r=float(self['shunt_input']), shunt_bat_r=float(self['shunt_battery']),
                    delay_I4=float(self['t_first']), delay_I1=float(self['t_3vsus']), delay_I2=float(self['t_all']), delay_I3=float(self['t_core']))

    def table(self, prefix):
        """All numbers of one kind: 't_' times in ms, 'v_' volts of the supplies (without the prefix)."""
        return {name if prefix == 't_' else name[2:]: self[name] for name in self.items if name.startswith(prefix)}
