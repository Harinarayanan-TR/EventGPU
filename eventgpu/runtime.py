"""Two execution paths for the same typed instruction stream."""
import ctypes as C
import math
import struct
import time
from collections import Counter
from pathlib import Path

from .device import Heap, PAGE, hardware
from .isa import Invalid, OPS, compile_ir, require

LIB = Path(__file__).resolve().parents[1]/'.local/build/libeventgpu.so'
FMT = {'i8':'b', 'i32':'i', 'f32':'f'}


def f32(x):
    try:
        value = struct.unpack('=f', struct.pack('=f', x))[0]
    except (OverflowError, struct.error) as exc:
        raise ArithmeticError('binary32 overflow') from exc
    if not math.isfinite(value):
        raise ArithmeticError('nonfinite result')
    return value


def pack(t, xs):
    require(type(xs) in (list, tuple) and len(xs)==t.count, 'input length mismatch')
    if t.dtype=='f32':
        require(all(type(x) in (float,int) and abs(x)<=3.4028234663852886e38 for x in xs),
                'expected finite binary32 data')
    elif t.dtype=='i8':
        require(all(type(x) is int and -128<=x<=127 for x in xs), 'expected signed bytes')
    return struct.pack(f'={t.count}{FMT[t.dtype]}',*xs)


def unpack(t, raw):
    return struct.unpack(f'={t.count}{FMT[t.dtype]}', raw)


def reference(op, a, b, dims):
    """Scalar oracle. Reductions round the product, then round each add."""
    if op==1:
        return [f32(x+y) for x,y in zip(a,b)]
    if op==2:
        return [f32(x-y) for x,y in zip(a,b)]
    if op==3:
        return [f32(x*y) for x,y in zip(a,b)]
    if op==4:
        return [x if x>0 else 0.0 for x in a]
    if op==5:
        acc = 0.0
        for x in a:
            acc = f32(acc+x)
        return [acc]
    if op not in (6,7,8):
        raise Invalid('unknown instruction')
    m,k,n = dims
    result = []
    for i in range(m):
        for j in range(n):
            acc = 0 if op==8 else 0.0
            for h in range(k):
                v = a[i*k+h]*b[h*n+j]
                acc = acc+v if op==8 else f32(acc+f32(v))
            result.append(acc)
    return result


class Native:
    def __init__(self):
        self.run = C.CDLL(str(LIB)).eg_kernel
        self.run.restype = C.c_int
        self.run.argtypes = [C.c_uint32]+[C.c_void_p,C.c_size_t]*3+[C.c_uint32]*3

    def dispatch(self, heap, inst, operands, out, dims):
        # The runtime derives sizes from validated types. Borrow only for this call.
        def region(pair):
            token, t = pair
            mapping = heap._entry(token,0,t.size)[1]
            return C.addressof(C.c_char.from_buffer(mapping)), t.size
        a = region(operands[0])
        b = region(operands[1]) if len(operands)==2 else (None,0)
        z = region(out)
        status = self.run(inst.opcode, *a, *b, *z, *dims)
        if status==2:
            raise ArithmeticError('nonfinite native result')
        if status:
            raise Invalid('native descriptor rejected')
        heap._entry(out[0],0,z[1])[2].update(range((z[1]+PAGE-1)//PAGE))


class Device:
    """Synchronous, single-caller CPU device. No global registration."""
    def __init__(self, backend='auto', budget=None, **options):
        require(backend in ('auto','cpu','reference'), 'unsupported backend')
        self.heap = Heap(budget, **options)
        self.native = None
        if backend!='reference' and (backend=='cpu' or LIB.is_file()):
            self.native = Native()
        self.backend = 'cpu' if self.native else 'reference'

    def info(self):
        return dict(name='EventGPU 1.0', id='eventgpu:cpu:0', backend=self.backend,
                    memory='private mappings in shared system RAM', hardware=hardware(),
                    formats=sorted(FMT), isa=2, operations=OPS, heap=self.heap.stats())

    def supports(self, program):
        try:
            compile_ir(program)
        except Invalid:
            return False
        return True

    def run(self, program, inputs, *, cancel=None, timeout=2.0):
        require(type(timeout) in (int,float) and 0<timeout<=30, 'invalid timeout')
        deadline = time.monotonic()+timeout
        def check():
            if time.monotonic() >= deadline or (cancel and cancel()):
                raise TimeoutError('dispatch cancelled or timed out')
        check()
        plan = compile_ir(program, optimize=bool(self.native))
        require(type(inputs) is dict and set(inputs)==dict(plan.inputs).keys(), 'input names mismatch')
        live = {}
        uses = Counter(s for inst in plan.code for s in inst.src)
        uses[plan.output] += 1
        def put(slot,t):
            live[slot] = (self.heap.allocate(t.size),t)
            return live[slot]
        def read(pair):
            token,t = pair
            return unpack(t,self.heap.read(token,0,t.size))
        try:
            for i,(name,t) in enumerate(plan.inputs):
                raw = pack(t,inputs[name])
                if uses[i]:
                    self.heap.write(put(i,t)[0],0,raw)
            for i,inst in enumerate(plan.code, len(plan.inputs)):
                check()
                args = [live[s] for s in inst.src]
                a = args[0][1]
                dims = (*a.shape,args[1][1].shape[1]) if inst.opcode in (7,8) else (1,a.count,1)
                out = put(i,inst.result)
                if self.native:
                    self.native.dispatch(self.heap,inst,args,out,dims)
                else:
                    ys = reference(inst.opcode,read(args[0]),read(args[1]) if len(args)>1 else (),dims)
                    self.heap.write(out[0],0,pack(inst.result,ys))
                for s in inst.src:
                    uses[s] -= 1
                    if not uses[s]:
                        self.heap.free(live.pop(s)[0])
            check()
            return list(read(live[plan.output]))
        finally:
            for token,_ in live.values():
                self.heap.free(token)
