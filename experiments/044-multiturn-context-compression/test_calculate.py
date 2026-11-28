"""Checks for experiment 044."""
from decimal import Decimal as D
from pathlib import Path
import json
import unittest

import calculate as c


class Test044(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.r = c.evaluate()

    def get(self, **kw):
        return next(r for r in self.r["runs"] if all(r[a] == b for a, b in kw.items()))

    def test_no_compression_grows_linearly_per_turn(self):
        t = self.get(policy="none", cache="off", mode="summary", model=c.LIGHT)["turns"]
        steps = {b["avg_call_input"] - a["avg_call_input"] for a, b in zip(t, t[1:])}
        self.assertEqual(len(steps), 1)
        self.assertEqual([x["orch_calls"] for x in t], [4] * 10)

    def test_summarize_plateaus_and_calls_summary_every_model_call(self):
        t = self.get(policy="summarize", cache="off", mode="summary", model=c.LIGHT)["turns"]
        self.assertEqual([x["summary_calls"] for x in t], [0, 0, 2, 4, 4, 4, 4, 4, 4, 4])
        self.assertEqual(len({x["avg_call_input"] for x in t[3:]}), 1)

    def test_summarize_breaks_cache_reads(self):
        t = self.get(policy="summarize", cache="auto", mode="summary", model=c.LIGHT)["turns"]
        self.assertEqual(sum(x["cache_read"] for x in t[3:]), 0)
        self.assertGreater(sum(x["cache_write"] for x in t[3:]), 0)

    def test_cache_only_reads_grow(self):
        t = self.get(policy="none", cache="auto", mode="summary", model=c.LIGHT)["turns"]
        self.assertGreater(t[-1]["cache_read"], t[2]["cache_read"])

    def test_first_turn_cheaper_helper(self):
        mk = lambda xs: {"turns": [{"turn": i + 1, "cum_orch_usd": str(x)} for i, x in enumerate(xs)]}
        self.assertEqual(c.first_turn_cheaper(mk([1, 3, 4]), mk([1, 2, 5])), 3)
        self.assertIsNone(c.first_turn_cheaper(mk([1, 3]), mk([1, 2])))

    def test_cumulative_is_sum_of_turns(self):
        t = self.get(policy="both", cache="off", mode="full", model=c.LIGHT)["turns"]
        self.assertEqual(sum(D(x["orch_usd"]) for x in t), D(t[-1]["cum_orch_usd"]))

    def test_result_json_is_reproducible(self):
        saved = json.loads((Path(__file__).resolve().parent / "result.json").read_text(encoding="utf-8"))
        self.assertEqual(json.loads(json.dumps(self.r, ensure_ascii=False)), saved)


if __name__ == "__main__":
    unittest.main()
