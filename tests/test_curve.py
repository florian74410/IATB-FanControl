import json
import unittest
from pathlib import Path

from src.iatb_fan import target_rpm, validate_curve

ROOT = Path(__file__).resolve().parents[1]
CURVE = json.loads((ROOT / "config" / "curve.json").read_text(encoding="utf-8"))
STEP_CURVE = json.loads((ROOT / "config" / "curve-step.json").read_text(encoding="utf-8"))


class CurveTests(unittest.TestCase):
    def test_curve_is_valid(self):
        validate_curve(CURVE)

    def test_interpolation_at_50(self):
        percent, rpm, _ = target_rpm(50, CURVE, 2000, 6200)
        self.assertEqual(percent, 50)
        self.assertEqual(rpm, 3100)

    def test_30_degrees_uses_35_percent_reference(self):
        percent, rpm, _ = target_rpm(30, CURVE, 2000, 6200)
        self.assertEqual(percent, 35)
        self.assertEqual(rpm, 2170)

    def test_interpolation_between_30_and_50(self):
        percent, rpm, _ = target_rpm(40, CURVE, 2000, 6200)
        self.assertEqual(percent, 42.5)
        self.assertEqual(rpm, 2635)

    def test_below_curve_clamps_to_minimum(self):
        _, rpm, _ = target_rpm(20, CURVE, 2000, 6200)
        self.assertEqual(rpm, 2000)

    def test_maximum_at_86(self):
        percent, rpm, _ = target_rpm(86, CURVE, 2000, 6200)
        self.assertEqual(percent, 100)
        self.assertEqual(rpm, 6200)

    def test_step_curve_keeps_minimum_until_39_degrees(self):
        percent, rpm, _ = target_rpm(39, STEP_CURVE, 2000, 6200)
        self.assertAlmostEqual(percent, 2000 / 6200 * 100, places=5)
        self.assertEqual(rpm, 2000)

    def test_step_curve_jumps_to_50_at_40_degrees(self):
        percent, rpm, _ = target_rpm(40, STEP_CURVE, 2000, 6200)
        self.assertEqual(percent, 50)
        self.assertEqual(rpm, 3100)

    def test_step_curve_keeps_50_percent_until_69(self):
        percent, rpm, _ = target_rpm(69, STEP_CURVE, 2000, 6200)
        self.assertEqual(percent, 50)
        self.assertEqual(rpm, 3100)

    def test_step_curve_jumps_to_70_at_70_degrees(self):
        percent, rpm, _ = target_rpm(70, STEP_CURVE, 2000, 6200)
        self.assertEqual(percent, 70)
        self.assertEqual(rpm, 4340)

    def test_step_curve_jumps_to_max_at_86_degrees(self):
        percent, rpm, _ = target_rpm(86, STEP_CURVE, 2000, 6200)
        self.assertEqual(percent, 100)
        self.assertEqual(rpm, 6200)

    def test_duplicate_temperatures_rejected(self):
        invalid = {"points": [
            {"temp_c": 30, "percent": 32},
            {"temp_c": 30, "percent": 50}
        ]}
        with self.assertRaises(ValueError):
            validate_curve(invalid)


if __name__ == "__main__":
    unittest.main()
