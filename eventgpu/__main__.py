"""Small JSON diagnostics. Only benchmark measures a workload."""
import argparse
import json
import sys
import time
from pathlib import Path

from . import Device, CapacityError, compile_ir, parse
from .device import Heap, MiB, PAGE
from .runtime import LIB

DENSE = Path(__file__).resolve().parents[1]/'examples/dense.json'


def read_program(path):
    with path.open('rb') as f:
        return parse(f.read(65537))


def memory(heap):
    token = heap.allocate(2*PAGE)
    try:
        reserved = heap.stats()
        heap.write(token, PAGE-1, b'ab')
        touched = heap.stats()
        try:
            heap.allocate(heap.maximum+1)
        except CapacityError:
            rejected = True
        else:
            raise RuntimeError('budget check failed')
    finally:
        heap.free(token)
    # Inject pressure into a separate simulated probe, never induce real pressure.
    mem = [8192*MiB, 4096*MiB]
    model = Heap(probe=lambda:mem)
    before = model.available()
    mem[1] = 2048*MiB
    pressure = dict(before_bytes=before, under_pressure_bytes=model.available())
    return dict(simulated_pressure=pressure, reserved=reserved, written=touched, oversized_rejected=rejected, freed=heap.stats())


def examples(device):
    add = dict(version=2, inputs={'a':['f32',3],'b':['f32',3]},
               ops=[['r','add','a','b']], output='r')
    x = dict(a=[1,2,3,4,5,6], b=[-1,2,-3,4,-5,6])
    qmm = dict(version=2, inputs={'a':['i8',2,3],'b':['i8',3,2]},
               ops=[['r','qmm','a','b']], output='r')
    return dict(backend=device.backend, add=device.run(add,dict(a=[1,2,3],b=[4,5,6])),
                matmul_relu=device.run(read_program(DENSE),x), qmm=device.run(qmm,x),
                heap=device.heap.stats())


def benchmark(device):
    p = read_program(DENSE)
    x = dict(a=[1,2,3,4,5,6], b=[-1,2,-3,4,-5,6])
    expected = [0,28,0,64]
    samples = []
    for _ in range(5):
        start = time.perf_counter_ns()
        actual = device.run(p,x)
        samples.append(time.perf_counter_ns()-start)
        if actual!=expected:
            raise RuntimeError('failed control result')
    return dict(workload='dense.json f32, full run including validation and allocation',
                result=actual, device=device.info(), samples_ns=samples)


def main():
    parser = argparse.ArgumentParser(prog='eventgpu')
    parser.add_argument('--backend', choices=['auto','cpu','reference'], default='auto')
    parser.add_argument('--budget-mib',type=int,default=None)
    subs = parser.add_subparsers(required=True,dest='action')
    subs.add_parser('validate').add_argument('path',type=Path)
    for cmd in ('info','devices','capabilities','diagnose','memory','demo','benchmark'):
        subs.add_parser(cmd)
    args = parser.parse_args()
    try:
        if args.action=='validate':
            plan = compile_ir(read_program(args.path))
            data = dict(inputs=plan.inputs, instructions=plan.code,
                        output_slot=plan.output, work_ceiling=plan.work)
        else:
            d = Device(args.backend, None if args.budget_mib is None else args.budget_mib*MiB)
            if args.action=='demo':
                data = examples(d)
            elif args.action=='memory':
                data = memory(d.heap)
            elif args.action=='benchmark':
                data = benchmark(d)
            else:
                info = d.info()
                data = {'info':info, 'devices':[info['id']],
                        'capabilities':{k:info[k] for k in ('isa','operations','formats','backend')},
                        'diagnose':dict(device=info,native_library=LIB.is_file(),
                                        python=sys.version.split()[0],gpu_dispatch=False)}[args.action]
        print(json.dumps(data,indent=2))
    except (OSError,MemoryError,ValueError,ArithmeticError,RuntimeError) as exc:
        parser.exit(2, f'eventgpu: {exc}\n')


if __name__=='__main__':
    main()
