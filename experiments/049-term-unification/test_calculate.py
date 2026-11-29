"""Checks for experiment 049: the cost calculation from the saved inputs (no embedding environment, no Docker needed)."""
from pathlib import Path
import json
import unittest

import calculate as C

HERE = Path(__file__).resolve().parent


class CostTest(unittest.TestCase):
    def test_cost_counts_only_terms_past_the_rules(self):
        r = C.rates()
        share = {"exact": 0.5, "normalize": 0.5, "bridge": 0, "embedding": 0, "small_ai": 0}
        self.assertEqual(float(C.cost(share, r, 4)["usd_per_request"]), 0)
        share = {"exact": 0, "normalize": 0, "bridge": 0, "embedding": 0, "small_ai": 1.0}
        self.assertAlmostEqual(float(C.cost(share, r, 0, terms=1)["usd_per_request"]), 750 * 1e-6 + 80 * 5e-6)

    def test_stored_result_scales_with_new_term_share(self):
        r = C.rates()
        share = C.INPUTS["stage_share_by_bridge"]["0.0"]
        full = float(C.cost(share, r, 4)["usd_per_request"])
        self.assertAlmostEqual(float(C.cost(share, r, 4, new_share=C.D("0.05"))["usd_per_request"]), full * 0.05, places=7)

    def test_stage_shares_add_up(self):
        for share in C.INPUTS["stage_share_by_bridge"].values():
            self.assertAlmostEqual(sum(share.values()), 1.0, places=3)

    def test_result_json_is_reproducible(self):
        saved = json.loads((HERE / "result.json").read_text(encoding="utf-8"))
        self.assertEqual(json.loads(json.dumps(C.evaluate(), ensure_ascii=False)), saved)

    def test_hypothesis_and_headline_numbers(self):
        res = C.evaluate()
        self.assertTrue(res["hypotheses"]["H3_term_cost_under_5pct_of_request"]["result"])
        self.assertEqual(res["cost"]["0.0"]["no_store"][C.LIGHT]["2"]["usd_per_request"], "0.00151468")
        self.assertLess(float(res["one_time_embedding"]["200000"]["upper_usd"]), 1)

    def test_no_host_paths(self):
        for name in ("inputs.json", "pg_measurement.json", "result.json"):
            self.assertNotIn("Users", (HERE / name).read_text(encoding="utf-8"))


if __name__ == "__main__":
    unittest.main()
