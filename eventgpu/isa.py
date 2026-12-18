"""EventIR 2 validation, SSA optimization and lowering to EventISA 2."""
import json
import math
import re
from typing import NamedTuple


class Invalid(ValueError):
    pass


class Type(NamedTuple):
    dtype: str
    shape: tuple

    @property
    def count(self):
        return math.prod(self.shape)

    @property
    def size(self):
        return self.count * {'f32':4, 'i8':1, 'i32':4}[self.dtype]


class Instruction(NamedTuple):
    opcode: int
    src: tuple
    result: Type


class Plan(NamedTuple):
    inputs: tuple
    code: tuple
    output: int
    work: int


OPS = {'add':1,'sub':2,'mul':3,'relu':4,'sum':5,'dot':6,'matmul':7,'qmm':8}
MAX_ELEMENTS = 65536
MAX_WORK = 500000


def require(value, message):
    if not value:
        raise Invalid(message)


def parse(raw):
    def unique(pairs):
        obj = dict(pairs)
        require(len(obj)==len(pairs), 'duplicate JSON key')
        return obj
    require(type(raw) is bytes and len(raw)<=65536, 'program exceeds 64 KiB')
    try:
        return json.loads(raw, object_pairs_hook=unique)
    except (ValueError, RecursionError) as exc:
        raise Invalid('invalid JSON: ' + str(exc)) from exc


def name(n):
    require(type(n) is str and re.fullmatch('[a-zA-Z_][a-zA-Z_0-9]{0,31}', n), 'invalid identifier')
    return n


def infer(op, args):
    require(op in OPS, 'unknown opcode')
    require(len(args)==(1 if op in ('relu','sum') else 2), 'invalid arity')
    a, b = args[0], args[-1]
    dtype = 'i8' if op=='qmm' else 'f32'
    require(a.dtype == b.dtype == dtype, 'wrong operand dtype')
    if op in ('matmul','qmm'):
        require(len(a.shape)==len(b.shape)==2 and a.shape[1]==b.shape[0], 'matrix mismatch')
        t = Type('i32' if op=='qmm' else 'f32',(a.shape[0], b.shape[1]))
        return t, 2*t.count*a.shape[1]
    require(a == b, 'shape mismatch')
    if op in ('dot','sum'):
        require(op=='sum' or len(a.shape)==1, 'dot requires vectors')
        return Type('f32',(1,)), a.count * (2 if op=='dot' else 1)
    return a, a.count


def compile_ir(program, optimize=True):
    require(type(program) is dict and set(program)=={'version','inputs','ops','output'},'invalid program keys')
    require(type(program['version']) is int and program['version']==2, 'require version 2')
    inputs, ops = program['inputs'], program['ops']
    require(type(inputs) is dict and 1<=len(inputs)<=16, 'require 1..16 inputs')
    require(type(ops) is list and len(ops)<=128,'too many operations')
    types = {}
    for n, d in inputs.items():
        name(n)
        require(type(d) is list and len(d) in (2,3) and d[0] in ('f32','i8'), 'invalid input type')
        require(all(type(x) is int and 1<=x<=4096 for x in d[1:]),'invalid dimensions')
        t = Type(d[0],tuple(d[1:]))
        require(t.count<=MAX_ELEMENTS,'input too large')
        types[n] = t
    work = 0
    for row in ops:
        require(type(row) is list and 3<=len(row)<=4,'invalid instruction')
        dest, op, *src = map(name, row)
        require(dest not in types and all(x in types for x in src), 'redefinition or missing operand')
        t, cost = infer(op, [types[x] for x in src])
        work += cost
        require(t.count<=MAX_ELEMENTS and work<=MAX_WORK, 'work limit exceeded')
        types[dest] = t
    output = name(program['output'])
    require(output in types, 'missing output')
    # All ops are pure. Validate even unreachable instructions before pruning.
    live = {output}
    for dst, _, *src in reversed(ops):
        if dst in live:
            live.update(src)
    slots = {n:i for i,n in enumerate(inputs)}
    code, seen = [], {}
    for dst,op,*src in ops:
        if dst not in live:
            continue
        inst = Instruction(OPS[op],tuple(slots[x] for x in src),types[dst])
        if optimize and inst in seen:
            slots[dst] = seen[inst]
        else:
            seen[inst] = slots[dst] = len(inputs)+len(code)
            code.append(inst)
    return Plan(tuple((n,types[n]) for n in inputs),tuple(code),slots[output],work)
