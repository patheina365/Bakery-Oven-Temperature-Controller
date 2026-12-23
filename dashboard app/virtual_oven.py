"""A simple heat model that stands in for the real oven.

These numbers are made up to give a believable cycle of a few minutes. They were
NOT measured on a real oven. To match your own box, record a heating and a
cooling curve, then adjust them.
"""
from controller import PROBE_DISCONNECTED

ROOM_C = 25
HEATER_C_PER_S = 1.2       # how fast one heater stage warms the elements
ELEMENT_RELEASE = 0.03     # share of element heat passed on per second
AIR_GAIN = 0.0066          # how strongly hot elements warm the air
LOSS_CLOSED = 0.0008       # heat lost through the walls
LOSS_FAN_REVERSE = 0.012   # extra loss while the fan pulls air out
LOSS_DOOR_OPEN = 0.010     # extra loss while the door is open
PROBE_SPREAD = (-0.02, 0, 0.025)  # inlet reads cooler, top reads hotter


class VirtualOven:
    def __init__(self):
        self.air_c = self.element_c = ROOM_C
        self.door_closed = True
        self.unplugged = [False, False, False]

    def step(self, seconds, heaters, fan_reverse):
        gap = self.element_c - self.air_c
        loss = LOSS_CLOSED
        if fan_reverse:
            loss += LOSS_FAN_REVERSE
        if not self.door_closed:
            loss += LOSS_DOOR_OPEN
        self.element_c += (HEATER_C_PER_S * heaters - ELEMENT_RELEASE * gap) * seconds
        self.air_c += (AIR_GAIN * gap - loss * (self.air_c - ROOM_C)) * seconds

    def add_heat(self, degrees):
        self.air_c += degrees
        self.element_c += degrees

    def read_probe(self, i):
        """A DS18B20 at 11-bit resolution reports steps of 0.125 C."""
        if self.unplugged[i]:
            return PROBE_DISCONNECTED
        t = self.air_c + PROBE_SPREAD[i] * (self.element_c - self.air_c)
        return min(125, round(t * 8) / 8)
