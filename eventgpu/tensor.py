"""Tiny synchronous MUL_MAT adapter for contiguous little-endian Q4_0 weights."""
import math
import struct

from .isa import Invalid, compile_ir, require


def _program(rows, width, batch):
    require(all(type(x) is int and 1<=x<=4096 for x in (rows,width,batch))
            and width%32==0, 'require complete Q4_0 blocks')
    return dict(version=2, inputs={'x':['f32',batch,width],'w':['f32',width,rows]},
                ops=[['y','matmul','x','w']], output='y')


class TensorBackend:
    def __init__(self, device):
        self.device = device

    def supports_op(self, operation, dtype, rows, width, batch, row_stride):
        if operation!='MUL_MAT' or dtype!='Q4_0':
            return False
        try:
            compile_ir(_program(rows,width,batch))
            return type(row_stride) is int and row_stride==18*(width//32)
        except Invalid:
            return False

    def project(self, packed, x, *, rows, width, batch=1):
        program = _program(rows,width,batch)
        compile_ir(program)
        require(type(packed) is bytes and len(packed)==rows*(width//32)*18, 'wrong Q4_0 length')
        # This reference path expands W transposed. Direct packed compute is future work.
        transposed = [0.0]*(rows*width)
        for block, (scale, digits) in enumerate(struct.iter_unpack('<e16s',packed)):
            require(math.isfinite(scale), 'nonfinite Q4_0 scale')
            row, first = divmod(block*32,width)
            for pos in range(32):
                nibble = (digits[pos%16] >> (4*(pos//16))) & 15
                transposed[(first+pos)*rows+row] = scale*(nibble-8)
        return self.device.run(program, {'w':transposed,'x':x})


def project_blocks(packed,x,*,rows,width):
    """One Q4_0 vector projection without expanding the whole weight matrix."""
    from .runtime import f32,pack
    from .isa import Type
    compile_ir(_program(rows,width,1))
    require(type(packed) is bytes and len(packed)==rows*width//32*18,'wrong length')
    a=struct.unpack('='+str(width)+'f',pack(Type('f32',(width,)),x))
    result=[]
    for r in range(rows):
        acc=0.
        for j in range(0,width,32):
            scale,d=struct.unpack_from('<e16s',packed,18*((r*width+j)//32))
            require(math.isfinite(scale),'Q4_0 scale')
            for k in range(32):
                w=scale*(((d[k%16]>>(4*(k//16)))&15)-8)
                acc=f32(acc+f32(w*a[j+k]))
        result.append(acc)
    return result
