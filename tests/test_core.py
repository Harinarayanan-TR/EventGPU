import ctypes as C
import random
import struct
import unittest
from unittest.mock import patch

from eventgpu import CapacityError, Device, Heap, Invalid, compile_ir, parse
from eventgpu.device import PAGE, MiB
from eventgpu.tensor import TensorBackend


def roomy():
    return 8192*MiB, 4096*MiB


def prog(op, shape, rhs=None):
    inputs = {'a':shape}
    if rhs is not None:
        inputs['b'] = rhs
    return dict(version=2, inputs=inputs, ops=[['z',op,*inputs]], output='z')


V = ['f32',3]
ADD = prog('add',V,V)
XY = dict(a=[1,2,3], b=[4,5,6])


class Memory(unittest.TestCase):
    def test_budget(self):
        for gib in (8,16,32,64):
            h = Heap(probe=lambda:(gib*1024*MiB,4096*MiB))
            self.assertEqual(h.maximum,gib*512*MiB)
            self.assertEqual(h.available(),32*MiB)
            self.assertEqual(h.used,0)
        self.assertEqual(Heap(123456,probe=roomy).available(),123456//PAGE*PAGE)
        for bad in (0,-1,True,0.1):
            self.assertRaises(ValueError,Heap,bad)

    def test_lazy_and_bounds(self):
        with Heap(probe=roomy) as h:
            b = h.allocate(PAGE+1)
            self.assertEqual(h.used,2*PAGE)
            self.assertEqual(h.stats()['written_page_bytes'],0)
            self.assertEqual(h.read(b,0,4),bytes(4))
            h.write(b,PAGE-1,b'xy')
            self.assertEqual(h.read(b,PAGE-1,2),b'xy')
            self.assertEqual(h.stats()['written_page_bytes'],2*PAGE)
            self.assertRaises(ValueError,h.write,b,PAGE,b'ab')
            self.assertRaises(ValueError,h.read,b,-1,0)
            self.assertRaises(ValueError,h.read,b,1,2**65)
        self.assertEqual(h.used,0)
        self.assertRaises(ValueError,h.free,b)

    def test_ownership(self):
        with Heap(probe=roomy) as h:
            b = h.allocate(1)
            self.assertRaises(ValueError,Heap(probe=roomy).free,b)
            with patch('eventgpu.device.os.getpid',return_value=h.pid+1):
                self.assertRaises(PermissionError,h.read,b,0,1)
                self.assertRaises(PermissionError,h.allocate,1)

    def test_dynamic_pressure(self):
        mem = list(roomy())
        with Heap(probe=lambda:mem) as h:
            b = h.allocate(2)
            mem[1] = 2000*MiB
            self.assertEqual(h.available(),0)
            self.assertRaises(CapacityError,h.allocate,1)
            self.assertEqual(h.read(b,0,2),bytes(2))
            mem[1] = 4096*MiB
            self.assertEqual(h.available(),h.cap-PAGE)
            self.assertRaises(CapacityError,h.allocate,h.cap)
            self.assertEqual(h.failures,2)

    def test_os_failure(self):
        h = Heap(probe=roomy)
        with patch('eventgpu.device.mmap.mmap',side_effect=OSError()):
            self.assertRaises(CapacityError,h.allocate,PAGE)
        self.assertEqual(h.used,0)


class Validation(unittest.TestCase):
    def test_parser(self):
        for raw in (b'{"x":0,"x":1}', b'['*5000, b' '*65537, b'\xff', b'{'):
            self.assertRaises(Invalid,parse,raw)

    def test_negative(self):
        for p in (None,dict(ADD,version=2.0),dict(ADD,output=4),dict(ADD,bad=True),
                  dict(ADD,ops=[['z','eval','a']]),dict(ADD,ops=[['z','add','a','z']]),
                  dict(ADD,ops=[['a','relu','a']]),dict(ADD,ops=[['z','add','a']]),
                  dict(ADD,ops=ADD['ops']+[['dead','unknown','a']]),
                  prog('matmul',V,V),prog('qmm',['i8',1,2],['i8',1,3]),
                  prog('sum',['i8',3]),prog('relu',['f32',True]),prog('dot',V,['f32',1]),
                  prog('mul',V,['i8',3]),prog('relu',['f32',257,256]),
                  prog('matmul',['f32',64,64],['f32',64,64])):
            self.assertRaises(Invalid,compile_ir,p)
            self.assertFalse(Device('reference',probe=roomy).supports(p))

    def test_bounded_mutations(self):
        rng = random.Random(1)
        for _ in range(64):
            row = ['z','add','a','b']
            row[rng.randrange(4)] = rng.choice([[],None,1,True,'!','a'*33])
            self.assertRaises(Invalid,compile_ir,dict(ADD, ops=[row]))


class Execution(unittest.TestCase):
    def setUp(self):
        self.ref, self.cpu = [Device(k,probe=roomy) for k in ('reference','cpu')]

    def tearDown(self):
        for d in (self.ref,self.cpu):
            self.assertEqual(d.heap.used,0)

    def check(self,p,x,want=None):
        a,b = self.ref.run(p,x),self.cpu.run(p,x)
        self.assertEqual(a,b)
        if want is not None:
            self.assertEqual(a,want)
        return b

    def test_vectors(self):
        for op,want in [('add',[5,7,9]),('sub',[-3,-3,-3]),('mul',[4,10,18]),('dot',[32])]:
            self.check(prog(op,V,V),XY,want)
        self.check(prog('sum',V),dict(a=[16777216,1,-16777216]),[0])
        b = self.check(prog('relu',V),dict(a=[-0.0,-1,2]),[0,0,2])
        self.assertEqual(struct.pack('=f',b[0]),bytes(4))

    def test_gemm_and_tile_tail(self):
        rng = random.Random(113)
        for m,k,n in [(1,1,1),(3,4,2),(2,7,31),(3,2,32),(2,3,33)]:
            for op,dt in [('matmul','f32'),('qmm','i8')]:
                def values(size):
                    return [rng.uniform(-3,3) if dt=='f32' else rng.randint(-128,127) for i in range(size)]
                self.check(prog(op,[dt,m,k],[dt,k,n]),dict(a=values(m*k),b=values(k*n)))
        self.check(prog('qmm',['i8',1,2],['i8',2,1]),dict(a=[-128,127],b=[-128,127]),[32513])

    def test_optimization_and_liveness(self):
        p = dict(ADD,ops=[['i','add','a','b'],['j','add','a','b'],
                          ['d','mul','b','a'],['z','sub','i','j']])
        self.assertEqual(len(compile_ir(p,False).code),3)
        self.assertEqual(len(compile_ir(p).code),2)
        self.check(p,XY,[0]*3)
        self.check(dict(ADD,ops=[],output='a'),XY,XY['a'])

    def test_cleanup(self):
        small = Device('cpu',cap=2*PAGE,probe=roomy)
        self.assertRaises(CapacityError,small.run,ADD,XY)
        self.assertEqual(small.heap.used,0)
        for d in (self.cpu,self.ref):
            it = iter([False,True])
            self.assertRaises(TimeoutError,d.run,ADD,XY,cancel=lambda:next(it))
            with patch('eventgpu.runtime.time.monotonic',side_effect=[0,0,3]):
                self.assertRaises(TimeoutError,d.run,ADD,XY)
            self.assertRaises(ArithmeticError,d.run,prog('mul',V,V),dict(a=[3e38]*3,b=[2]*3))
            for b in ([False]*3,[],[float('nan')]*3,[float('inf')]*3):
                self.assertRaises(Invalid,d.run,ADD,dict(XY,b=b))

    def test_native_descriptors(self):
        a,b,z = (C.c_float(1) for _ in range(3))
        for op,sz,k in [(99,4,1),(1,1,1),(1,4,2),(7,4,0xffffffff)]:
            self.assertEqual(self.cpu.native.run(op,C.byref(a),sz,C.byref(b),4,C.byref(z),4,1,k,1),1)

    def test_packed(self):
        # Two rows, each with two blocks. Position 0 uses low, 16 high nibble.
        block = struct.pack('<e',0.5)+bytes([0xf1])+bytes([0x88])*15
        zero = struct.pack('<e',1)+bytes([0x88])*16
        x = [1]+[0]*15+[2]+[0]*15
        for d in (self.cpu,self.ref):
            backend = TensorBackend(d)
            self.assertTrue(backend.supports_op('MUL_MAT','Q4_0',2,64,2,36))
            self.assertFalse(backend.supports_op('MUL_MAT','Q4_0',2,64,2,40))
            self.assertFalse(backend.supports_op('MUL_MAT','Q4_0',2,31,2,18))
            self.assertEqual(backend.project(block+zero+zero+block,x+[0]*64+x,rows=2,width=64,batch=2),
                             [3.5,0,0,3.5])
            for bad in [block[:-1],struct.pack('<e',float('nan'))+block[2:]]:
                self.assertRaises(Invalid,backend.project,bad,x,rows=1,width=32)

    def test_vector_tails_and_subnormals(self):
        tiny = 2.0**-149
        for n in [4,7,16,33]:
            t = ['f32',n]
            values = ([tiny,-tiny,-0.0,0.125,1.7,-0.5]*6)[:n]
            for op in ['add','mul','sub']:
                p = prog(op,t,t)
                data = dict(a=values, b=[2]*n)
                a,b = (d.run(p,data) for d in (self.ref,self.cpu))
                self.assertEqual(struct.pack(f'={n}f',*a),struct.pack(f'={n}f',*b))
