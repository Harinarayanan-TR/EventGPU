"""Small pure f32 scalar/vec3 SSA extension. Local IR only, no source injection."""
import math
import numpy as np
from .isa import require

class Kernel:
    def __init__(self,inputs,ops,result):
        require(type(inputs)==list and 0<len(inputs)<=16 and all(type(n)==int and n in (1,3) for n in inputs),'lanes')
        require(type(ops)==list and len(ops)<=128,'work')
        self.inputs=tuple(inputs);self.types=inputs[:];self.code=[]
        self.index=list(range(len(inputs)));seen={}
        for row in ops:
            require(type(row)==tuple and len(row)>=2,'instruction')
            op,*src=row
            require(op in ('add','sub','mul','select','exp','dot','min','max','neg'),'operation')
            require(len(src)==(3 if op=='select' else 1 if op in ('neg','exp') else 2)
                    and all(type(i)==int and 0<=i<len(self.index) for i in src),'operands')
            src=tuple(self.index[i] for i in src)
            t=[self.types[i] for i in src]
            if op=='dot':require(t==[3,3],'dot')
            if op=='select':require(t[0]==1 and t[1]==t[2],'select')
            key=(op,src)
            if key not in seen:
                seen[key]=len(self.types)
                self.types.append(1 if op=='dot' else max(t));self.code.append(key)
            self.index.append(seen[key])
        require(type(result)==int and 0<=result<len(self.index),'output')
        self.result=self.index[result]
        self.live={self.result}
        for j,(_,src) in reversed(list(enumerate(self.code,len(inputs)))):
            if j in self.live:self.live.update(src)

    def reference(self,*args):
        require(len(args)==len(self.inputs),'arity')
        v=[np.array(a,dtype=np.float32) for a in args]
        require(all(x.shape==(() if t==1 else (3,)) and np.isfinite(x).all() for x,t in zip(v,self.inputs)),'arguments')
        fn=dict(add=np.add,sub=np.subtract,mul=np.multiply,exp=np.exp,neg=np.negative,
                min=np.minimum,max=np.maximum,dot=np.dot,select=lambda a,b,c:b if a>0 else c)
        with np.errstate(over='raise',invalid='raise'):
            for j,(op,src) in enumerate(self.code,len(self.inputs)):
                v.append(fn[op](*(v[i] for i in src)) if j in self.live else None)
        return v[self.result]

    def glsl(self):
        ty=['float' if n==1 else 'vec3' for n in self.types]
        decl=lambda j:ty[j]+' a'+str(j)
        lines=[ty[self.result]+' fused('+','.join(map(decl,range(len(self.inputs))))+'){']
        for j,(op,src) in enumerate(self.code,len(self.inputs)):
            if j not in self.live:continue
            s=['a'+str(i) for i in src]
            if op=='select':expr=f'({s[0]}>0.0?{s[1]}:{s[2]})'
            elif op in ('mul','add','sub'):expr=dict(mul='*',add='+',sub='-')[op].join(s)
            elif op=='neg':expr='-'+s[0]
            else:
                if op in ('min','max') and self.types[src[0]]<self.types[src[1]]:s.reverse()
                expr=op+'('+','.join(s)+')'
            lines.append(decl(j)+'='+expr+';')
        return '\n'.join(lines+['return a%d;}'%self.result])

# I_out = S + (I_in - S) exp(-delta_tau). Vector source, grey extinction.
SLAB=Kernel([3,3,1],[('neg',2),('exp',3),('sub',0,1),('mul',5,4),('add',1,6)],7)
