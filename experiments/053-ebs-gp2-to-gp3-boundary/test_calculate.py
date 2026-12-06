"""Checks for experiment 053."""
from decimal import Decimal as D
from pathlib import Path
import json
import subprocess
import unittest

import calculate as c

HERE = Path(__file__).resolve().parent
INFRAFIT_PY = HERE.parents[2] / "InfraFit" / ".venv" / "Scripts" / "python.exe"


class Test053(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.r = c.evaluate()

    def test_gp2_performance_table(self):
        self.assertEqual(c.gp2_performance(8), {"baseline_iops": 100, "peak_iops": 3000, "peak_mibps": 128, "throughput_is_burst": False})
        self.assertEqual(c.gp2_performance(1000)["peak_iops"], 3000)
        self.assertEqual(c.gp2_performance(2000)["peak_iops"], 6000)
        self.assertEqual(c.gp2_performance(6000)["peak_iops"], 16000)
        self.assertTrue(c.gp2_performance(200)["throughput_is_burst"])
        self.assertEqual(c.gp2_performance(334)["peak_mibps"], 250)

    def test_gp3_cost_formula(self):
        self.assertEqual(c.gp3_cost(100), D("9.12"))
        self.assertEqual(c.gp3_cost(2000, 6000, 250), D("182.4") + 3000 * D("0.0057") + 125 * D("0.0456"))

    def test_decisions_follow_rule(self):
        self.assertEqual(c.decide(1000)["decision"], "candidate")
        self.assertEqual(c.decide(1001)["decision"], "hold")
        self.assertEqual(c.decide(200)["decision"], "keep")          # buying 250 MiB/s costs more than the storage saving
        self.assertEqual(c.decide(2000, 1200, 60)["code"], "ebs-gp3-base-covers")

    def test_headroom_never_exceeds_gp2(self):
        d = c.decide(20, 2900, 120)
        self.assertEqual((d["gp3_iops"], d["gp3_mibps"]), (3000, 128))

    def test_all_settings_feasible_for_gp3(self):
        self.assertTrue(all(g["gp3_feasible"] for g in self.r["grid"]))

    def test_fixture_expected_decisions(self):
        for case in self.r["fixture_cases"]:
            exp = next(x for x in c.load_fixture()["cases"] if x["id"] == case["id"])["expected_decision"]
            self.assertEqual(case["decision"], exp, case["id"])

    def test_infrafit_cross_check(self):
        saved = json.loads((HERE / "infrafit_check.json").read_text(encoding="utf-8"))
        if INFRAFIT_PY.exists():
            out = subprocess.run([str(INFRAFIT_PY), "-B", "check_infrafit.py"], cwd=HERE, capture_output=True, text=True, encoding="utf-8", check=True)
            self.assertEqual(json.loads(out.stdout), saved)
        self.assertTrue(saved["all_equal"])
        self.assertTrue(saved["decisions_match"])

    def test_result_json_is_reproducible(self):
        saved = json.loads((HERE / "result.json").read_text(encoding="utf-8"))
        self.assertEqual(json.loads(json.dumps(self.r, ensure_ascii=False)), saved)


if __name__ == "__main__":
    unittest.main()
