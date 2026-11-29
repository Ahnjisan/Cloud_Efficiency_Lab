"""Checks for experiment 050 (calculation only, no AWS)."""
from decimal import Decimal as D
from pathlib import Path
import json
import unittest

import calculate as C

HERE = Path(__file__).resolve().parent


class ModelTest(unittest.TestCase):
    def setUp(self):
        self.r = C.rates()

    def test_survivors_follow_the_pass_rates(self):
        b4, b5, left = C.survivors(4)
        self.assertEqual((b4, b5, left), (D("1.904"), D("1.1424"), D("0.91392")))

    def test_card_cost_by_hand(self):
        c = C.card(self.r, "batch")                      # Haiku 4.5 batch 0.50 / 2.50 USD per 1M
        judge = (D("1.904") + D("1.1424")) * (1800 * D("0.5") + 50 * D("2.5")) / C.M
        summary = ((D("0.91392") * 1500 + 500) * D("0.5") + 400 * D("2.5")) / C.M
        self.assertEqual(c["filter"], judge)
        self.assertEqual(c["summary"], summary)
        self.assertEqual(C.card(self.r, "rule")["filter"], 0)

    def test_batch_is_half_of_realtime_for_the_llm_part(self):
        b, live = C.card(self.r, "batch"), C.card(self.r, "realtime")
        self.assertEqual((b["filter"] + b["summary"]) * 2, live["filter"] + live["summary"])

    def test_refresh_scales_with_change_and_keeps_compute(self):
        c = C.card(self.r, "batch")
        self.assertEqual(C.refresh(self.r, D(0), method="batch"), c["compute"])
        self.assertEqual(C.refresh(self.r, D(1), method="batch"), c["total"])

    def test_all_scope_has_no_on_demand_cost(self):
        x = C.monthly(self.r, **{**C.BASE, "scope": "all"})
        self.assertEqual(x["parts"]["out_of_scope_on_demand"], 0)
        self.assertEqual(x["cards"], 100_000)

    def test_monthly_parts_add_up(self):
        p = C.monthly(self.r, **C.BASE)["parts"]
        self.assertEqual(sum(v for k, v in p.items() if k != "total"), p["total"])

    def test_breakeven_definition(self):
        b = C.breakeven(self.r, 1, D("0.3"))
        self.assertEqual(b["lookups_per_month"] * b["on_demand_usd_per_lookup"], b["prebuilt_usd_per_card_month"])

    def test_registry_calls(self):
        g = C.registry(100_000)
        self.assertEqual((g["full_calls"], g["full_days_dev_quota"], g["full_days_ops_quota"]), (2000, 2, 1))
        self.assertEqual(C.registry(200_000, 2000, "2.5")["full_calls"], 7000)
        self.assertGreaterEqual(g["weekly_calls_with_change_filter"], g["keywords"])     # the company name is mandatory, so every keyword costs a call

    def test_wait_is_deterministic_and_cold_adds_the_start(self):
        a, b = C.wait_times(10, True, runs=500), C.wait_times(10, True, runs=500)
        self.assertEqual(a, b)
        warm = C.wait_times(10, False, runs=500)
        self.assertAlmostEqual(a["p50_s"] - warm["p50_s"], 120 + C.POD_START_S, delta=0.11)


class SavedResultTest(unittest.TestCase):
    def test_result_json_is_reproducible(self):
        saved = json.loads((HERE / "result.json").read_text(encoding="utf-8"))
        self.assertEqual(json.loads(json.dumps(C.evaluate(), ensure_ascii=False)), saved)

    def test_no_real_names_or_host_paths(self):
        text = (HERE / "result.json").read_text(encoding="utf-8")
        self.assertNotIn("Users", text)
        self.assertNotIn("arn:aws", text)


if __name__ == "__main__":
    unittest.main()
