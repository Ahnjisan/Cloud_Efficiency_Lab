"""Checks for experiment 042 and the evaluation-set example file."""
from decimal import Decimal as D
from pathlib import Path
import json
import unittest

import calculate as c

HERE = Path(__file__).resolve().parent


class Test042(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.r = c.evaluate()

    def get(self, **kw):
        return D(next(x for x in self.r["configs"] if all(x[a] == b for a, b in kw.items()))["usd_per_request"])

    def test_fallback_and_route_formulas(self):
        base = dict(pair="4.x", turns=3)
        light, top = self.get(config="all_light", **base), self.get(config="all_top", **base)
        self.assertEqual(self.get(config="light_fallback", fallback="0.30", rule_share="0", **base), (light + D("0.3") * top).quantize(c.Q))
        self.assertEqual(self.get(config="light_route", fallback="0.30", rule_share="0", **base), (D("0.7") * light + D("0.3") * top).quantize(c.Q))

    def test_breakeven_is_one_minus_price_ratio(self):
        b = next(x for x in self.r["breakeven"] if x["pair"] == "4.x" and x["turns"] == 3)
        self.assertAlmostEqual(b["fallback_breakeven"], 2 / 3, places=4)

    def test_rule_path_removes_four_calls_per_turn(self):
        self.assertEqual(self.r["calls"]["no_rule"] - self.r["calls"]["rule"], 4 * 3)

    def test_mix(self):
        self.assertEqual(c.mix((D(10), D(6)), D("0.25")), D(9))

    def test_synthesis_only_between_light_and_top(self):
        base = dict(pair="4.x", turns=3)
        syn = self.get(config="synthesis_top_only", rule_share="0", **base)
        self.assertTrue(self.get(config="all_light", **base) < syn < self.get(config="all_top", **base))

    def test_evalset_example_matches_schema(self):
        rows = [json.loads(x) for x in (HERE / "evalset-example.jsonl").read_text(encoding="utf-8").splitlines() if x.strip()]
        self.assertGreaterEqual(len(rows), 5)
        for row in rows:
            self.assertEqual(set(row), {"case_id", "request", "difficulty", "rule_resolvable", "expected", "notes"})
            self.assertEqual(set(row["expected"]), {"item_code", "decision", "vendor_ids", "must_cite"})
            self.assertIn(row["expected"]["decision"], ("repair", "buy", "ask_user"))
            self.assertIn(row["difficulty"], ("easy", "medium", "hard"))
        self.assertEqual(len({r["case_id"] for r in rows}), len(rows))

    def test_result_json_is_reproducible(self):
        saved = json.loads((HERE / "result.json").read_text(encoding="utf-8"))
        self.assertEqual(json.loads(json.dumps(self.r, ensure_ascii=False)), saved)


if __name__ == "__main__":
    unittest.main()
