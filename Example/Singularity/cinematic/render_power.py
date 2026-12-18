"""Shared power gate for EventRay master renders on this laptop."""
from pathlib import Path
from typing import NamedTuple

MIN_CHARGE = 50


class Power(NamedTuple):
    online: int
    charge: int

    @property
    def allowed(self):
        if self.online == 1:
            return True
        return self.online == 0 and MIN_CHARGE <= self.charge <= 100

    @property
    def reason(self):
        if self.allowed:
            return ''
        if self.online == 0 and 0 <= self.charge < MIN_CHARGE:
            return f'Battery {self.charge}% below {MIN_CHARGE}%, waiting for AC'
        return 'Power telemetry unavailable'


def read_number(path):
    try:
        return int(path.read_text())
    except (OSError, ValueError):
        return -1


class Supply:
    def __init__(self, root=Path('/sys/class/power_supply')):
        self.adapter = next(root.glob('ADP*/online'), root/'ADP1/online')
        self.capacity = next(root.glob('BAT*/capacity'), root/'BAT0/capacity')

    def read(self):
        return Power(read_number(self.adapter), read_number(self.capacity))


if __name__ == '__main__':
    power = Supply().read()
    if not power.allowed:
        print(power.reason)
        raise SystemExit(1)
