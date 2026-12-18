import contextlib
import io
import json
import unittest
from unittest.mock import patch
from eventgpu.__main__ import main


class Diagnostics(unittest.TestCase):
    def cli(self,*args):
        output = io.StringIO()
        with patch('sys.argv',['eventgpu',*args]), contextlib.redirect_stdout(output):
            main()
        return json.loads(output.getvalue())

    def test_queries(self):
        self.assertEqual(self.cli('devices'),['eventgpu:cpu:0'])
        self.assertFalse(self.cli('diagnose')['gpu_dispatch'])
        self.assertEqual(self.cli('capabilities')['isa'],2)
        self.assertEqual(self.cli('validate','examples/dense.json')['output_slot'],3)

    def test_example(self):
        for backend in ('reference','cpu'):
            data = self.cli('--backend',backend,'demo')
            self.assertEqual(data['matmul_relu'],[0,28,0,64])
            self.assertEqual(data['heap']['allocations'],0)
        mem = self.cli('--budget-mib','1','memory')
        self.assertEqual(mem['freed']['session_cap_bytes'],1<<20)
        self.assertTrue(mem['oversized_rejected'])
        self.assertEqual(mem['simulated_pressure']['under_pressure_bytes'],0)
