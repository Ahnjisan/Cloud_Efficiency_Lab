"""Checks for experiment 043."""
from decimal import Decimal as D
from pathlib import Path
import json
import unittest

import calculate as c


class Test043(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.r = c.evaluate()

    def pick(self, **kw):
        return next(g for g in self.r["grid"] if all(g[a] == b for a, b in kw.items()))

    def test_call_counts(self):
        self.assertEqual(self.pick(structure="single", rows=50, mode="full", cache=False, model=c.LIGHT)["calls"], 8)
        self.assertEqual(self.pick(structure="tree", rows=50, mode="full", cache=False, model=c.LIGHT)["calls"], 20)

    def test_uncached_cost_formula(self):
        g = self.pick(structure="tree", rows=50, mode="summary", cache=False, model=c.LIGHT)
        self.assertEqual(D(g["usd_per_request"]), (D(g["input_tokens"]) * 1 + D(g["output_tokens"]) * 5) / 10 ** 6)

    def test_top_model_is_three_times_light_without_cache(self):
        a = self.pick(structure="single", rows=50, mode="full", cache=False, model=c.LIGHT)
        b = self.pick(structure="single", rows=50, mode="full", cache=False, model=c.TOP)
        self.assertEqual(D(b["usd_per_request"]), 3 * D(a["usd_per_request"]))

    def test_expected_retry_cost(self):
        self.assertEqual(c.expected(D(10), [D(2), D(3), D(4)], D("0.5"), 1), D(11))
        self.assertEqual(c.expected(D(10), [D(2), D(3), D(4)], D("0.5"), 3), D("12.25"))

    def test_small_tree_contexts_never_reach_haiku_cache_minimum(self):
        g = self.pick(structure="tree", rows=10, mode="summary", cache=True, model=c.LIGHT)
        self.assertEqual(g["cache_read"], 0)

    def test_result_json_is_reproducible(self):
        saved = json.loads((Path(__file__).resolve().parent / "result.json").read_text(encoding="utf-8"))
        self.assertEqual(json.loads(json.dumps(self.r, ensure_ascii=False)), saved)


if __name__ == "__main__":
    unittest.main()
