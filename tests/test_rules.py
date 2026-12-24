import unittest

from src.iatb_fan import RuleEngine

RULES = {
    "mode": "simulation",
    "low_idle": {"enabled": True, "activate_below_cpu_percent": 20,
                 "deactivate_above_cpu_percent": 25, "target_rpm": 2000},
    "powerful": {"enabled": True, "activate_above_cpu_percent": 90,
                 "deactivate_below_cpu_percent": 80, "target_percent": 85},
    "thermal_guard": {"enabled": True, "activate_at_celsius": 70,
                      "clear_below_celsius": 65, "clear_after_seconds": 10,
                      "minimum_target_percent": 70},
    "thermal_max": {"enabled": True, "activate_at_celsius": 86,
                    "clear_below_celsius": 82, "clear_after_seconds": 10,
                    "target_percent": 100},
    "zero_rpm": {"enabled": False},
}


class RuleEngineTests(unittest.TestCase):
    def setUp(self):
        self.engine = RuleEngine(RULES, clock=lambda: 0.0)

    def update(self, temp, load, now=0):
        return self.engine.update(temp, load, 50, 3100, 2000, 6200, now=now)

    def test_low_idle_uses_minimum_only_below_20_percent(self):
        result = self.update(40, 10)
        self.assertEqual(result["action"], "LOW_IDLE")
        self.assertEqual(result["target"], 2000)

    def test_powerful_overrides_low_idle(self):
        result = self.update(40, 95)
        self.assertEqual(result["action"], "POWERFUL")
        self.assertEqual(result["target"], 5270)

    def test_thermal_guard_overrides_powerful(self):
        result = self.update(72, 95)
        self.assertEqual(result["action"], "THERMAL_GUARD")
        self.assertGreaterEqual(result["percent"], 70)

    def test_thermal_max_has_highest_priority(self):
        result = self.update(86, 95)
        self.assertEqual(result["action"], "THERMAL_MAX")
        self.assertEqual(result["target"], 6200)

    def test_thermal_guard_clears_only_after_10_seconds_below_65(self):
        self.update(72, 50, now=0)
        self.update(64, 50, now=1)
        self.assertTrue(self.engine.active["thermal_guard"])
        self.update(66, 50, now=8)
        self.assertTrue(self.engine.active["thermal_guard"])
        self.update(64, 50, now=9)
        self.assertTrue(self.engine.active["thermal_guard"])
        result = self.update(64, 50, now=19)
        self.assertFalse(self.engine.active["thermal_guard"])
        self.assertEqual(result["action"], "CURVE")

    def test_simulated_target_never_requests_zero_rpm(self):
        result = self.update(25, 10)
        self.assertGreaterEqual(result["target"], 2000)


if __name__ == "__main__":
    unittest.main()
