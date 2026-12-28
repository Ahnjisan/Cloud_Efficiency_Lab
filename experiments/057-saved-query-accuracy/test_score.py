import unittest

import reuse
import score

STOCK = {"i1": 1.0, "i2": 2.0, "i3": 3.0, "i4": 4.0, "i5": 5.0}
Q = "MATCH ... WHERE v.n >= $min RETURN p.itemKey AS item_id LIMIT 100"


def fake(query, params):
    """A tiny database: >= $min, or a planted error."""
    if "BROKEN" in query:
        return {"error": "syntax"}
    if "ALL" in query:
        return {"items": sorted(STOCK)}
    low = params["min"] if "$min" in query else 2
    return {"items": sorted(i for i, v in STOCK.items() if (v <= low if "<=" in query else v >= low))}


def condition(n, value, query=Q, params=None, kind="ge", key=("value", "ge", 1), spec="S"):
    answer = [i for i, v in STOCK.items() if (v >= value if kind == "ge" else v <= value)]
    return {"spec": {"spec_id": spec, "spec_name": "Supply 5V rail", "type": "scalar"}, "normal": f"Supply 5V rail {value}V 이상", "key": key,
            "c": {"id": f"{spec}-{n}", "kind": kind, "target": "값", "values": ["x"], "context": "", "answer": answer},
            "queries": [((query, params or {"source": "s", "min": value, "unit": "V"}), None)] * 3}


class Reuse(unittest.TestCase):
    def q(self, text):
        return reuse.quantities(text, "Spec 12", "")

    def test_reads_values_and_units(self):
        self.assertEqual(self.q("Spec 12 -40°C ~ 125°C와 일치"), [(-40, "°C"), (125, "°C")])
        self.assertEqual(self.q("Spec 12 1,000kHz 또는 2.5 kHz"), [(1000, "kHz"), (2.5, "kHz")])
        self.assertEqual(self.q("Spec 12 8비트 이상 10비트 이하"), [(8, "비트"), (10, "비트")])
        self.assertEqual(self.q("Spec 12 0.45V/µs 미만"), [(0.45, "V/μs")])

    def refuse(self, reason, query, params, old, new):
        with self.assertRaises(reuse.NotReusable) as e:
            reuse.substitute(query, params, old, new)
        self.assertEqual(str(e.exception), reason)

    def test_swaps_one_to_one(self):
        self.assertEqual(reuse.substitute(Q, {"spec_id": "4", "min": 4, "unit": "V"}, [(4, "V")], [(2.5, "V")]), {"spec_id": "4", "min": 2.5, "unit": "V"})
        self.assertEqual(reuse.substitute("... IN $v", {"v": [3, 1]}, [(1, ""), (3, "")], [(7, ""), (9, "")]), {"v": [9, 7]})

    def test_refuses_what_is_not_one_to_one(self):
        self.refuse("value written in the query", "WHERE n = 4 AND m = $x", {"x": 4}, [(4, "V")], [(5, "V")])
        self.refuse("several parameters hold the value", Q, {"a": 4, "b": 4}, [(4, "V")], [(5, "V")])
        self.refuse("no parameter holds the value", Q, {"a": 4000}, [(4, "V")], [(5, "V")])
        self.refuse("a parameter with an unknown number", Q, {"a": 4, "tolerance": 0.01}, [(4, "V")], [(5, "V")])
        self.refuse("value inside a text parameter", Q, {"a": "4V"}, [(4, "V")], [(5, "V")])
        self.refuse("different unit", Q, {"a": 4}, [(4, "V")], [(5, "mV")])
        self.refuse("different number of values", Q, {"a": [4, 5]}, [(4, ""), (5, "")], [(5, "")])

    def test_limit_is_not_a_value(self):
        self.assertEqual(reuse.substitute("... n = $x LIMIT 100", {"x": 100}, [(100, "")], [(5, "")]), {"x": 5})
        self.assertEqual(reuse.substitute("... n = $x LIMIT $top", {"x": 4, "top": 100}, [(4, "")], [(5, "")]), {"x": 5, "top": 100})


class Score(unittest.TestCase):
    def run_all(self, *conditions, key="K2a"):
        return score.summary(score.reused(fake, score.fresh(fake, list(conditions)), score.KEYS[key]))

    def test_right_queries_give_no_difference(self):
        r = self.run_all(condition(1, 2), condition(2, 3), condition(3, 4))
        self.assertEqual((r["reused"], r["exact"], r["difference"], r["wrong_after_wrong"]), (18, 1, 0, 0))

    def test_planted_wrong_query_is_caught(self):
        r = self.run_all(condition(1, 2, query=Q + " ALL"), condition(2, 3))
        self.assertEqual((r["exact"], r["wrong_after_wrong"], r["wrong_after_right"]), (0.5, 3, 0))
        self.assertEqual(r["difference"], 0)                          # condition 2 loses 1, condition 1 gains 1

    def test_planted_wrong_key_is_caught(self):
        up = condition(1, 2)
        down = condition(2, 4, query=Q.replace(">=", "<="), kind="le", key=("value", "ge", 1))      # the LLM called it "ge"
        self.assertEqual(self.run_all(up, down)["pairs"], 0)
        up, down = condition(1, 2), condition(2, 4, query=Q.replace(">=", "<="), kind="le", key=("value", "ge", 1))
        r = self.run_all(up, down, key="K2b")
        self.assertEqual((r["exact"], r["wrong_key_pairs"], r["wrong_after_right"], r["difference"]), (0, 6, 6, -1))

    def test_query_with_error_is_never_saved(self):
        r = self.run_all(condition(1, 2, query=Q + " BROKEN"), condition(2, 3))
        self.assertEqual((r["reused"], r["difference"]), (3, 1))

    def test_literal_is_refused_not_repaired(self):
        r = self.run_all(condition(1, 2, query="WHERE v.n >= 2 LIMIT 100", params={"unit": "V"}), condition(2, 3))
        self.assertEqual((r["reused"], r["refused"]), (3, {"value written in the query": 3}))

    def test_verdict_limits(self):
        self.assertEqual(score.verdict({"specs": 31, "low": -0.04, "high": 0.1}), "통과")
        self.assertEqual(score.verdict({"specs": 31, "low": -0.05, "high": 0.1}), "판단 보류")
        self.assertEqual(score.verdict({"specs": 31, "low": -0.3, "high": -0.06}), "실패")
        self.assertIn("보류", score.verdict({"specs": 24, "low": 0, "high": 0}))

    def test_bootstrap_draws_whole_specs(self):
        pairs = [{"spec": f"S{i}", "taker": f"{i}-{j}", "ok": i % 2 == 0, "a_rate": 0.5, "refused": None} for i in range(4) for j in range(500)]
        d = score.difference(pairs)
        self.assertEqual((d["specs"], d["difference"], d["low"], d["high"]), (4, 0, -0.5, 0.5))      # 2,000 rows do not make it narrower

    def test_bad_key_is_no_key(self):
        self.assertIsNone(score.llm_key({"reuse_key": {"target": "voltage", "operator": "eq", "value_count": 1}}))
        self.assertIsNone(score.llm_key(None))


if __name__ == "__main__":
    unittest.main()
