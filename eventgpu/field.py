"""Opt-in EventMath interpolation experiment. Independent of ISA strict dispatch."""
import math
from .isa import require

TABLE = tuple(1.0/(1+i/32) for i in range(33))
BOUND = 1/4096 + 2**-49


def reciprocal(x, *, tolerance=0.0):
    """Return (y, interpolation error bound, used table). Reference is binary64 1/x."""
    require(type(x) is float and math.isfinite(x) and x!=0, 'finite nonzero float required')
    require(type(tolerance) is float and math.isfinite(tolerance) and tolerance>=0,
            'expected a finite nonnegative tolerance')
    if 1<=x<=2 and tolerance>=BOUND:
        i = min(int((x-1)*32),31)
        f = (x-1)*32-i
        return TABLE[i]+f*(TABLE[i+1]-TABLE[i]), BOUND, True
    y = 1.0/x
    if not math.isfinite(y):
        raise ArithmeticError('reference overflow')
    return y, 0.0, False
