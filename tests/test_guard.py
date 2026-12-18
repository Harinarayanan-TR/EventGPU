import runpy
import unittest


class Guard(unittest.TestCase):
    def test_rejects_bad_conditions(self):
        reason = runpy.run_path('tools/guard')['reason']
        row = dict(queue='recent',gpu_fraction=0.3,phase='ramp',duty='30%',temp_C=72,
                   available_MiB=4000,swap_pages=0,disk_GiB=40,cpu_pct=15,last_s=16,recent_mean_s=20)
        self.assertEqual(reason(row),'')
        for key, bad in [('queue','stale'),('gpu_fraction',None),('gpu_fraction',.94),
                         ('phase','cooling'),('duty','0%'),('temp_C',78),('temp_C',-1),
                         ('available_MiB',1200),('swap_pages',1),('disk_GiB',8),
                         ('cpu_pct',66),('last_s',110)]:
            self.assertTrue(reason(dict(row,**{key:bad})),key)
