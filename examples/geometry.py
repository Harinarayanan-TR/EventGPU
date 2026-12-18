"""Orthographic +Z rays through a unit sphere at (0,0,3). Tiny numeric fixture."""
from math import sqrt
from eventgpu.isa import require


def depths(device, x, y):
    require(type(x) is list and type(y) is list and 0<len(x)==len(y)<=4096, 'invalid rays')
    # b^2 - c = 1 - x^2 - y^2. Grazing decisions follow binary32 arithmetic.
    program = dict(version=2, inputs={name:['f32',len(x)] for name in ('x','y','ones')},
                   ops=[['xx','mul','x','x'],['yy','mul','y','y'],
                        ['r2','add','xx','yy'],['disc','sub','ones','r2']],output='disc')
    values = device.run(program,dict(x=x,y=y,ones=[1]*len(x)))
    return [None if n<0 else 3.0-sqrt(n) for n in values]
