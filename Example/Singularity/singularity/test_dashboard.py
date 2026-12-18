"""Test the monitor without running the producer or touching its queue."""
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from dashboard import dashboard, progress


class DashboardTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.q = Path(tmp.name) / 'four'
        (self.q / 'work').mkdir(parents=True)
        self.cfg = dict(frames=6, group=2, size=[4096, 2160], bits=16, fps=30)
        (self.q / 'manifest.json').write_text(json.dumps(self.cfg))

    def stamp(self, i):
        p = self.q / 'work' / f'{i:06}.json'
        p.write_text(json.dumps({'i': i, 'seconds': 10}))
        p.with_suffix('.raw').write_bytes(b'frame')

    def test_group_overlap_and_eta(self):
        for i in range(3):
            self.stamp(i)
        self.assertEqual(progress(self.q, self.cfg)[:5], (3, 0, 10, 3, 30))
        (self.q / '000000.mp4').write_bytes(b'video')
        frames = [dict(i=i, seconds=10) for i in range(2)]
        (self.q / '000000.json').write_text(json.dumps(dict(frames=frames, encode_s=4)))
        self.assertEqual(progress(self.q, self.cfg)[:5], (3, 1, 10, 3, 38))
        for i in range(2):
            (self.q / 'work' / f'{i:06}.raw').unlink()
        self.assertEqual(progress(self.q, self.cfg)[:5], (3, 1, 10, 3, 38))

    @patch('dashboard.service', return_value='active')
    def test_zero_based_and_pause(self, _):
        self.stamp(0)
        (self.q / 'work/000001.json').write_text('{')
        lines = dashboard(self.q, 72, True)
        self.assertIn('16.67%', lines[3])
        self.assertIn('1 / 6 frames saved', lines[4])
        self.assertIn('5 left', lines[4])
        self.assertIn('Finish', lines[5])
        (self.q / 'pause').touch()
        self.assertNotIn('Finish', dashboard(self.q, 72, False)[5])


    @patch('dashboard.service', return_value='active')
    def test_compact_dashboard_and_logs(self, _):
        self.stamp(0)
        (self.q/'governor.log').write_text(
            '2026-12-16 16:50:52 42% duty  ramp  71 C  thr 79  GPU  other CPU 19%  available 4123 MiB\n')
        (self.q/'proof.log').write_text('2026-12-16 16:50:52 PASS through frame 0  1 frames checked\n')
        (self.q/'run.log').write_text("four 0/6 0.00s  10.000s  71 C  ('Full', 100)\n")
        (self.q/'telemetry-123.csv').write_text('4,72,79,4180,0.1,0.564,120,712,100,0\n')
        lines = dashboard(self.q, 74, True, 19, unicode=True)
        text = '\n'.join(lines)
        for key in ('RENDERING', 'Frame 2', '16.67%', 'The Silence', '00:00:01',
                    '42%', '56%', 'Temp 71 C', 'Throttles 79', 'Other CPU 19%', '4123M',
                    '1 frames checked', '1/2', '10.000s', '16:50:52', '4s'):
            self.assertIn(key, text)
        self.assertLessEqual(len(lines), 19)
        self.assertTrue(all(len(line) <= 74 for line in lines))
        raw = dashboard(self.q, 74, True, 19, logs=True)
        self.assertIn("four 0/6 0.00s  10.000s  71 C  ('Full', 100)", '\n'.join(raw))

    @patch('dashboard.service', return_value='active')
    def test_thermal_hold_and_resize(self, _):
        self.stamp(0)
        (self.q/'governor.log').write_text(
            '2026-12-16 16:50:52 0% duty  cooling  82 C  thr 79  GPU  other CPU 19%  available 4123 MiB\n')
        (self.q/'run.log').write_text('some line\033[2J\n')
        for cols, rows in [(44, 12), (68, 19), (74, 19), (100, 32)]:
            lines = dashboard(self.q, cols, True, rows)
            self.assertIn('COOLING', lines[0])
            self.assertIn('16.67%', lines[3])
            self.assertNotIn('Finish', lines[5])
            self.assertNotIn('\033', '\n'.join(lines))
            self.assertLessEqual(len(lines), rows)
            self.assertTrue(all(len(line) <= cols for line in lines))


if __name__ == '__main__':
    unittest.main()
