"""Exercise the terminal presentation using only disposable queue data."""
import json
import os
from pathlib import Path
import re
import tempfile
import unittest

import premiere


class PremiereTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        root = Path(tmp.name)
        self.folder = root / 'queue/four'
        self.folder.mkdir(parents=True)
        self.cfg = dict(profile='four', mode='master', frames=7200, fps=30,
                        group=30, bits=16, size=[4096, 2160])
        (self.folder / 'manifest.json').write_text(json.dumps(self.cfg))
        self.media = root / 'four.mp4'
        self.marker = self.folder / 'completed.json'
        self.stamp = dict(sha256='a' * 64, frames=7200, path='four.mp4')

    def publish(self):
        self.media.write_bytes(b'test')
        self.marker.write_text(json.dumps(self.stamp))

    def test_requires_published_master(self):
        self.media.write_bytes(b'test')
        self.assertIsNone(premiere.published(self.folder))
        for wrong in ('{', '[]', '{}', *[json.dumps({**self.stamp, **change}) for change in
                      (dict(frames=7199), dict(sha256=None), dict(path='screen.mp4'))]):
            self.marker.write_text(wrong)
            self.assertIsNone(premiere.published(self.folder))
        self.publish()
        self.assertEqual(premiere.published(self.folder), self.stamp['sha256'])
        os.utime(self.marker, (1, 1))
        self.assertIsNone(premiere.published(self.folder))
        self.publish()
        self.media.unlink()
        self.assertIsNone(premiere.published(self.folder))
        self.media.touch()
        self.assertIsNone(premiere.published(self.folder))

    def test_layout(self):
        for width, height in ((31, 12), (44, 15), (74, 19), (94, 26), (112, 42)):
            for color, utf8 in ((False, False), (True, True)):
                for elapsed in (0, 6, 16):
                    lines = premiere.card(width, height, self.stamp['sha256'], elapsed, color, utf8)
                    self.assertLessEqual(len(lines), height)
                    raw = [re.sub(r'\x1b\[[\d;]+m', '', line) for line in lines]
                    self.assertTrue(all(len(line) <= width for line in raw))
                    self.assertIn(premiere.TITLE, ' '.join(' '.join(raw).split()))
                    if utf8:
                        self.assertRegex(''.join(raw), '[\u2801-\u28ff]')
                    else:
                        self.assertTrue(''.join(lines).isascii())
                        self.assertNotIn('\x1b', ''.join(lines))


if __name__ == '__main__':
    unittest.main()
