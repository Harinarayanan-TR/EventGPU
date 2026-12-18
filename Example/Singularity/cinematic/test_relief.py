"""Exercise the hold policy without changing the system profile."""
import tempfile
import time
import unittest
from pathlib import Path
from thermal_relief import LIMIT, recent, release_reason


class ReliefTest(unittest.TestCase):
    def test_repeated_stops(self):
        with tempfile.TemporaryDirectory() as tmp:
            log = Path(tmp) / 'governor.log'
            now = int(time.time())
            def entry(age, phase):
                stamp = time.strftime('%F %T', time.localtime(now-age))
                return f'{stamp} 0% duty  {phase}  82 C  thr 10  GPU\n'
            log.write_text(entry(70, 'cooling') + entry(60, 'ramp') +
                           entry(50, 'cooling') + entry(40, 'cooling') +
                           entry(37, 'recovery') + entry(33, 'cooling') +
                           entry(21, 'recovery') + entry(7, 'cooling'))
            self.assertEqual(recent(log, now, 0), (3, True, False))
            self.assertEqual(recent(log, now, now - 30), (1, True, False))
            self.assertFalse(recent(log, now+30, 0)[1])
            with log.open('a') as f:
                f.write(entry(2, 'battery'))
            self.assertFalse(recent(log, now, 0)[1])

    def test_truncated_history_and_hardware_throttle(self):
        with tempfile.TemporaryDirectory() as tmp:
            log = Path(tmp) / 'governor.log'
            now = int(time.time())
            stamp = time.strftime('%F %T', time.localtime(now-1))
            log.write_text('broken old row' * 3000 + '\n' +
                           f'{stamp} 0% duty  cooling  82 C  thr 10  GPU\n' +
                           f'{stamp} 0% duty  cooling  78 C  thr 13  GPU\n')
            self.assertEqual(recent(log, now, 0), (1, True, True))
            self.assertEqual(recent(log, now, now), (0, True, False))

    def test_release(self):
        self.assertFalse(release_reason(29, 25, True))
        self.assertFalse(release_reason(45, 19, True))
        self.assertEqual(release_reason(46, 20, True), 'cooled')
        self.assertEqual(release_reason(LIMIT, 0, True), 'time limit')
        self.assertEqual(release_reason(1, 0, False), 'queue inactive')


if __name__ == '__main__':
    unittest.main()
