"""The laptop most tests begin with: switched off, its adapter in, the temperature of the processor fixed.

On the page an adapter starts the laptop by itself and the processor warms up with its load. A test that is about that says so.
"""
from x415sim.core import sim
from x415sim.core.actions import BEFORE


class Sim(sim.Sim):
    def __init__(self, strings, image=None, name='', **options):
        super().__init__(strings, image, name, **{**BEFORE, **options})
