import tempfile
import unittest
from pathlib import Path

from eventgpu import Device, Invalid
from eventgpu.field import reciprocal, BOUND
from eventgpu.tune import frontier, record
from examples.geometry import depths


class Labs(unittest.TestCase):
    def test_surrogate(self):
        for i in range(257):
            x = 1.0+i/256
            pred,err,used = reciprocal(x,tolerance=BOUND)
            self.assertTrue(used)
            self.assertLessEqual(abs(pred-1/x),err)
            self.assertEqual(reciprocal(x),(1/x,0.0,False))
        self.assertFalse(reciprocal(0.5,tolerance=1.0)[2])
        self.assertRaises(Invalid,reciprocal,0.0)
        self.assertRaises(Invalid,reciprocal,float('nan'))

    def test_offline_selection(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp)/'synthetic.jsonl'
            def trial(name,t,e,ok=True,temp=64,group='a'):
                record(path,group,name,exact=ok,ns=t,max_error=0,peak_bytes=4096,
                       energy_uj=e,temp_c=temp)
            trial('reference',21,2)
            trial('cpu',10,3)
            trial('cpu',11,3)
            trial('cpu',1,1,False)
            trial('cpu',1,1,temp=80)
            trial('cpu',1,1,group='b')
            self.assertRaises(Invalid,trial,'cpu',float('nan'),1)
            self.assertRaises(Invalid,trial,'cpu',1,0)
            self.assertEqual([r['cost'][0] for r in frontier(path,'a')],[21,10])

    def test_rays(self):
        for key in ('cpu','reference'):
            d = Device(key,probe=lambda:(2**33,2**32))
            self.assertEqual(depths(d,[0,1,2],[0,0,0]),[2,3,None])
