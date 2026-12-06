"""Checks for experiment 051."""
from decimal import Decimal as D
from pathlib import Path
import json
import unittest

import calculate as c

HERE = Path(__file__).resolve().parent


class Test051(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.r = c.evaluate()

    def test_discount_from_public_price(self):
        p = c.prices()
        self.assertEqual(p["t3.medium"]["discount_now_vs_own_od"], 1 - D("0.0169") / D("0.052"))
        self.assertEqual(p["t3.medium"]["advisor_savings"], D("0.59"))

    def test_cheapest_combination_ignores_arch_only_when_flagged(self):
        rows = {tuple(x["types"]): x for x in self.r["cheapest_combinations"]}
        self.assertEqual(len(rows), 7)
        self.assertEqual(rows[("t3.medium", "t3a.medium", "t4g.medium")]["cheapest_now"], "t3.medium")
        self.assertTrue(rows[("t3.medium", "t4g.medium")]["multi_arch"])
        self.assertFalse(rows[("t3.medium", "t3a.medium")]["multi_arch"])

    def test_project_schedule(self):
        x = c.project_cost(discount=D("0.60"))
        self.assertEqual(x["test_on_demand"], D(2 * 16 * 10) * D("0.052"))
        self.assertEqual(x["demo_on_demand"], D(2 * 8 * 24) * D("0.052"))
        self.assertEqual(x["saving"], D(320) * D("0.052") * D("0.60"))

    def test_rerun_cost_uses_interruption_upper_bound(self):
        x = c.project_cost(spot_price=D("0.0169"), interruption_upper=D("0.05"))
        self.assertEqual(x["expected_interruptions"], D(320) / 730 * D("0.05"))
        self.assertEqual(x["rerun_usd"], x["expected_interruptions"] * 1 * 2 * D("0.052"))

    def test_public_extract_has_no_account_data(self):
        text = (HERE / "spot-public-2026-12-07.json").read_text(encoding="utf-8")
        self.assertNotIn("Account", text)
        self.assertNotIn("arn:aws", text)

    def test_measurement_records(self):
        path = HERE / "measurement.json"
        if not path.exists():
            self.assertEqual(self.r["simulation"]["status"], "not_run")
            return
        m = json.loads(path.read_text(encoding="utf-8"))
        for res in m["results"]:
            if "error" in res:
                continue
            self.assertTrue(res["worker_restored"] or "restore_note" in res, res["rep"])
            for name, j in res["jobs"].items():
                if j.get("start_step") is not None and name.startswith("nockpt"):
                    self.assertEqual(j["start_step"], 0)

    def test_result_json_is_reproducible(self):
        saved = json.loads((HERE / "result.json").read_text(encoding="utf-8"))
        self.assertEqual(json.loads(json.dumps(self.r, ensure_ascii=False)), saved)


if __name__ == "__main__":
    unittest.main()
