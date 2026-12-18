import unittest,struct,os
import numpy as np
from eventgpu import Invalid,CapacityError
from eventgpu.lanes import Kernel,SLAB
from eventgpu.tensor import project_blocks
from eventgpu.grid import Grid
class Lanes(unittest.TestCase):
    def test_graph(self):
        q=Kernel([1,3],[('dot',1,1),('neg',1),('neg',1),('select',0,1,3)],5)
        self.assertEqual(len(q.code),3)
        self.assertNotIn('dot',q.glsl())
        np.testing.assert_array_equal(q.reference(-1,[1,2,3]),[-1,-2,-3])
        for row in [('exp',-1),('mul',0,1),('bad',0),('dot',0,0)]:
            self.assertRaises(Invalid,Kernel,[1],[row],1)
    def test_q4(self):
        self.assertEqual(project_blocks(struct.pack('<e16s',.5,bytes([0x98]*16)),list(range(32)),rows=1,width=32),[188])
        self.assertRaises(Invalid,project_blocks,b'',[],rows=1,width=32)

@unittest.skipUnless(os.getenv('EVENTGPU_TEST_GL')=='1','optional EGL backend')
class Graphics(unittest.TestCase):
    def test_diff(self):
        g=Grid()
        code=SLAB.glsl()+'\nvec3 pixel(int x,int y){return fused(vec3(0),vec3(.1,.5,1.),float(y)/11.);}'
        a=g.run(code,19,47,rows=8,packed=False)
        b=g.run(code,19,47,rows=32,packed=False)
        np.testing.assert_array_equal(a,b)
        ref=np.array([SLAB.reference([0]*3,[.1,.5,1.],i/11) for i in range(47)])
        np.testing.assert_allclose(a[:,0],ref,atol=4e-7)
        self.assertRaises(Invalid,g.run,code,0,1)
        self.assertRaises(Invalid,g.run,code,1,1,[float('nan')])
        g.ceiling=64
        self.assertRaises(CapacityError,g.run,code,4,5)
