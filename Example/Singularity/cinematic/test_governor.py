import unittest
import tempfile
from pathlib import Path
from governor import Policy, window
from render_power import Supply


class GovernorTest(unittest.TestCase):
    def setUp(self):
        self.p = Policy()

    def stable(self, n):
        for _ in range(n):
            self.p.adjust(73, .29, 3480, .03, 0)
        return self.p.level

    def test_ramp(self):
        self.assertEqual(self.stable(2), 34)
        self.assertEqual(self.stable(1), 42)
        self.assertEqual(self.stable(90), 100)

    def test_pressure(self):
        for load in [(80, .2, 3600, 0, 0), (65, .75, 3600, 0, 0),
                     (65, .2, 2300, 0, 0), (65, .2, 3800, 2, 0),
                     (65, .2, 3800, 0, 911)]:
            self.stable(110)
            self.p.adjust(*load)
            self.assertEqual(self.p.level, 91)
            self.assertEqual(self.stable(2), 91)
            self.assertEqual(self.stable(1), 99)

    def test_thermal_hysteresis(self):
        self.assertEqual(self.p.guard(1, 82, True, False), 'cooling')
        self.assertEqual(self.p.guard(3, 78, True, False), 'cooling')
        self.assertIsNone(self.p.guard(4, 74, True, False))
        self.assertEqual(self.p.guard(5, 73, True, True), 'cooling')
        self.assertEqual(self.p.guard(8, 72, True, False), 'cooling')
        self.assertIsNone(self.p.guard(9, 72, True, False))
        self.assertEqual(self.stable(2), 24)

    def test_single_cut_per_excursion_and_full_cooldown(self):
        self.stable(90)
        self.assertEqual(self.p.guard(0, 82, True, False), 'cooling')
        self.assertEqual(self.p.guard(.5, 83, True, False), 'cooling')
        self.assertEqual(self.p.level, 75)
        self.assertEqual(self.p.guard(1, 74, True, False), 'cooling')
        self.assertIsNone(self.p.guard(2, 74, True, False))
        self.assertEqual(self.stable(3), 83)
        self.p.guard(3, 89, True, True)
        self.p.guard(4, 83, True, False)
        self.assertEqual(self.p.guard(6, 70, True, False), 'cooling')
        self.assertIsNone(self.p.guard(7, 70, True, False))
        self.assertEqual(self.p.level, 24)

    def test_encoder_and_warm_control(self):
        self.stable(90)
        self.p.phase(True)
        self.assertEqual(self.p.level, 34)
        self.assertEqual(self.stable(3), 42)
        self.p.phase(True)
        self.assertEqual(self.p.level, 42)
        self.p.phase(False)
        self.assertEqual(self.p.adjust(78, .12, 3410, 0, 0), 'warm')
        self.assertEqual(self.p.level, 39)

    def test_fail_closed_and_restart(self):
        for temp, ac in [(63, False), (-1, True), (0, True)]:
            self.stable(90)
            self.assertIsNotNone(self.p.guard(1, temp, ac, False))
            self.assertIsNone(self.p.guard(2, 64, True, False))
            self.assertEqual(self.stable(2), 34)

    def test_heat_budget_recovers(self):
        self.stable(90)
        self.p.guard(1, 83, True, False)
        self.p.guard(2, 73, True, False)
        self.p.guard(5, 82, True, False)
        self.p.guard(6, 73, True, False)
        self.assertLess(self.p.ceiling, 100)
        self.assertLessEqual(self.stable(9), self.p.ceiling)
        self.assertEqual(self.stable(150), 100)
        self.assertEqual(self.p.adjust(74, .2, 3400, 0, 0, peak=81), 'warm')
        self.assertEqual(self.p.adjust(75, .5, 3400, 0, 0), 'warm')
        for _ in range(20):
            self.p.adjust(79, .1, 3300, 0, 0)
        self.assertEqual(self.p.level, 6)
        self.assertGreater(window(False, 6), 2 * window(False, 18))
        self.assertAlmostEqual(window(False, 6) * .06, .017)
        self.assertEqual(window(True, 10), .025)

    def test_battery_transitions(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            ac = root / 'ADP1/online'
            charge = root / 'BAT0/capacity'
            ac.parent.mkdir()
            charge.parent.mkdir()
            ac.write_text('1')
            charge.write_text('10')
            ps = Supply(root)
            for connected, percent, expected in [
                    (1, 10, None), (0, 100, None), (0, 51, None), (0, 50, None),
                    (0, 49, 'battery'), (1, 49, None), (0, 48, 'battery'),
                    (0, 50, None), (0, 0, 'battery')]:
                ac.write_text(str(connected))
                charge.write_text(str(percent))
                power = ps.read()
                self.assertEqual(self.p.guard(1, 70, power.allowed, False), expected)
                self.assertEqual(bool(power.reason), bool(expected))
            charge.write_text('bad')
            self.assertFalse(ps.read().allowed)
            charge.unlink()
            self.assertFalse(ps.read().allowed)
            ac.write_text('1')
            self.assertTrue(ps.read().allowed)
            ac.unlink()
            self.assertFalse(ps.read().allowed)


if __name__ == '__main__':
    unittest.main()
