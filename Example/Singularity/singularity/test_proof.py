"""Check publication and cross-group continuity without a GPU."""
import hashlib
import json
import tempfile
import unittest
from pathlib import Path

from proof import Proof


class ProofTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.path = Path(tmp.name)
        self.proof = Proof(self.path)

    def publish(self, start):
        video = self.path / f'{start:06}.mp4'
        data = b'encoded sample'
        video.write_bytes(data)
        frames = [dict(i=i, t=i/30, mean=1, samples=4, sha=f'{i:064x}')
                  for i in range(start, start + 30)]
        record = dict(sha256=hashlib.sha256(data).hexdigest(), bytes=len(data), frames=frames)
        video.with_suffix('.json').write_text(json.dumps(record))
        return record

    def test_power_heat_and_corruption(self):
        self.publish(0)
        for args in [(72, 4000, False), (74, 4000, True), (70, 2000, True)]:
            self.proof.poll(*args)
            self.assertEqual(self.proof.index, 0)
        self.proof.poll(71, 4000, True)
        self.assertEqual(self.proof.index, 30)
        self.publish(30)
        (self.path / '000030.mp4').write_bytes(b'bad')
        self.proof.poll(71, 4000, True)
        self.assertEqual(self.proof.index, 30)
        self.assertIn('checksum', self.proof.error)

    def test_cross_group(self):
        record = self.publish(180)
        self.proof.index = 180
        self.proof.previous = record['frames'][0]['sha']
        with self.assertRaisesRegex(ValueError, 'repeated'):
            self.proof.check(record)
        self.proof.previous = None
        self.proof.check(record)
        for field in ('samples', 'i', 't', 'mean'):
            bad = self.publish(180)
            bad['frames'][3][field] = 0
            with self.assertRaises(ValueError):
                self.proof.check(bad)


if __name__ == '__main__':
    unittest.main()
