import json
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock

from src import iatb_fan_watchdog as watchdog


class WatchdogTests(unittest.TestCase):
    def runner_for(self, states):
        def runner(args, **kwargs):
            unit = args[-1]
            state = states.get(unit, "unknown")
            return subprocess.CompletedProcess(args, 0 if state == "active" else 3,
                                               stdout=state + "\n", stderr="")
        return runner

    def test_mbpfan_active_is_default_controller(self):
        data = watchdog.collect_status(self.runner_for({
            "mbpfan.service": "active",
            "iatb-fan-controller.service": "inactive",
        }))
        self.assertEqual(data["controller"], "mbpfan")
        self.assertFalse(data["hardware_writes_enabled"])
        self.assertFalse(data["handover_ready"])

    def test_both_active_is_reported_as_conflict_without_switching(self):
        data = watchdog.collect_status(self.runner_for({
            "mbpfan.service": "active",
            "iatb-fan-controller.service": "active",
        }))
        self.assertEqual(data["controller"], "conflict")
        self.assertIn("CONFLIT", data["message"])
        self.assertFalse(data["hardware_writes_enabled"])

    def test_missing_mbpfan_is_not_assumed_safe(self):
        data = watchdog.collect_status(self.runner_for({
            "mbpfan.service": "inactive",
            "iatb-fan-controller.service": "inactive",
        }))
        self.assertEqual(data["controller"], "unknown")
        self.assertIn("ATTENTION", data["message"])

    def test_systemctl_failure_returns_unknown(self):
        def fail(*args, **kwargs):
            raise OSError("systemctl unavailable")
        self.assertEqual(watchdog.systemd_state("mbpfan.service", fail), "unknown")

    def test_status_is_written_atomically_as_valid_json(self):
        data = watchdog.collect_status(self.runner_for({
            "mbpfan.service": "active",
            "iatb-fan-controller.service": "inactive",
        }))
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp) / "status.json"
            watchdog.publish_status(data, path)
            loaded = json.loads(path.read_text(encoding="utf-8"))
            self.assertEqual(loaded["version"], watchdog.VERSION)
            self.assertFalse(loaded["hardware_writes_enabled"])
            self.assertEqual(list(Path(temp).glob("*.tmp-*")), [])

    def test_once_loop_publishes_one_snapshot(self):
        runner = self.runner_for({
            "mbpfan.service": "active",
            "iatb-fan-controller.service": "inactive",
        })
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp) / "status.json"
            self.assertEqual(watchdog.run_loop(once=True, state_file=path, runner=runner), 0)
            self.assertTrue(path.exists())


if __name__ == "__main__":
    unittest.main()
