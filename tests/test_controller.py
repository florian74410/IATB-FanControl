import unittest
from src.iatb_fan_controller import Rules, curve_target
CURVE={"interpolation":"linear","zero_rpm":{"enabled":False},"points":[
 {"name":"P1_MIN","temp_c":30,"percent":35},{"name":"P2_MED","temp_c":50,"percent":50},
 {"name":"P3_HIGH","temp_c":70,"percent":70},{"name":"P4_MAX","temp_c":86,"percent":100}]}
RULES={"zero_rpm":{"enabled":False},
 "low_idle":{"enabled":True,"activate_below_cpu_percent":20,"deactivate_above_cpu_percent":25,"target_rpm":2000},
 "powerful":{"enabled":True,"activate_above_cpu_percent":90,"deactivate_below_cpu_percent":80,"target_percent":85},
 "thermal_guard":{"enabled":True,"activate_at_celsius":70,"clear_below_celsius":65,"clear_after_seconds":10,"minimum_target_percent":70},
 "thermal_max":{"enabled":True,"activate_at_celsius":86,"clear_below_celsius":82,"clear_after_seconds":10,"target_percent":100}}
class ControllerTests(unittest.TestCase):
 def test_interpolation_at_50(self): self.assertEqual(curve_target(50,CURVE,2000,6200)[:2],(50,3100))
 def test_below_curve_clamps_min(self): self.assertEqual(curve_target(20,CURVE,2000,6200)[1],2000)
 def test_86_requests_max(self): self.assertEqual(curve_target(86,CURVE,2000,6200)[1],6200)
 def test_never_zero_rpm(self): self.assertGreaterEqual(curve_target(-10,CURVE,2000,6200)[1],2000)
 def test_zero_rpm_rejected(self):
  with self.assertRaises(ValueError): curve_target(40,{**CURVE,"zero_rpm":{"enabled":True}},2000,6200)
 def test_thermal_max_overrides_powerful(self):
  _,rpm,action,_=Rules(RULES).target(86,95,50,3100,2000,6200,1)
  self.assertEqual((action,rpm),("THERMAL_MAX",6200))
 def test_thermal_guard_overrides_powerful(self):
  _,rpm,action,_=Rules(RULES).target(72,95,50,3100,2000,6200,1)
  self.assertEqual(action,"THERMAL_GUARD"); self.assertGreaterEqual(rpm,4340)
 def test_powerful_overrides_low_idle(self):
  _,rpm,action,_=Rules(RULES).target(40,95,50,3100,2000,6200,1)
  self.assertEqual((action,rpm),("POWERFUL",5270))
if __name__=="__main__": unittest.main()
