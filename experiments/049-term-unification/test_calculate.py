"""Checks for experiment 049: synthetic data, stage flow and the saved measurement (no embedding environment, no Docker needed)."""
from pathlib import Path
import collections
import hashlib
import json
import unittest

import calculate as C
import terms as T

HERE = Path(__file__).resolve().parent


class DataTest(unittest.TestCase):
    def setUp(self):
        self.expr, self.rows = T.build()
        self.raw = collections.Counter(p for r in self.rows for p in T.split_phrase(r["phrase"]))

    def test_same_seed_same_data(self):
        self.assertEqual(T.build()[1][:50], self.rows[:50])
        self.assertEqual(T.bridges(self.rows), T.bridges(self.rows))

    def test_normalize_and_split(self):
        self.assertEqual(T.normalize(" CNC-가공 등"), "cnc가공")
        self.assertEqual(T.normalize("하우징(케이스)"), T.normalize("하우징 케이스"))
        self.assertEqual(T.split_phrase("컴퓨터,에어콘,가스공조기기 등,  ,  ,"), ["컴퓨터", "에어콘", "가스공조기기 등"])

    def test_no_key_belongs_to_two_concepts(self):
        seen = {}
        for e, c in self.expr.items():
            self.assertEqual(seen.setdefault(T.normalize(e), c), c, e)

    def test_phrases_look_like_the_registry(self):
        phrases = [r["phrase"] for r in self.rows]
        self.assertTrue(any(p.endswith(",  ,  ,") for p in phrases))
        self.assertTrue(any(p.endswith(" 등") for p in phrases))
        self.assertTrue(any(len(ps) != len(set(ps)) for ps in (T.split_phrase(p) for p in phrases)))
        self.assertEqual({c for r in self.rows for c in r["concepts"]}, {c[0] for c in T.CONCEPTS})

    def test_internal_term_kinds_match_what_they_claim(self):
        keys = {T.normalize(p) for p in self.raw}
        truth = T.truth_by_key(self.expr)
        for t in T.internal_terms():
            key = T.normalize(t["term"])
            if t["kind"] == "exact":
                self.assertIn(t["term"], self.raw, t)
            elif t["kind"] == "variant":
                self.assertTrue(t["term"] not in self.raw and key in keys, t)
            else:
                self.assertNotIn(key, keys, t)
            if key in truth:
                self.assertEqual(truth[key], t["concept"], t)
        self.assertEqual(len(T.internal_terms()), 3 * len(T.CONCEPTS))

    def test_bridge_sets_are_nested(self):
        order = [b["order"] for b in T.bridges(self.rows)]
        self.assertEqual(len(set(order)), len(order))
        self.assertLess(sum(o < 0.3 for o in order), sum(o < 0.7 for o in order))


class FlowTest(unittest.TestCase):
    def test_stage_order_and_bounds(self):
        items = [{"concept": "a", "bridge_order": o} for o in (0.1, 0.1, 0.1, 0.5, 0.9, 0.9)]
        recs = [{"e": True, "n": True, "d": "a", "c": True, "k": ["a"], "b": "a"},            # exact wins over everything
                {"e": False, "n": True, "d": "b", "c": True, "k": ["a"], "b": "a"},           # normalised hit in a cluster of another concept: wrong
                {"e": False, "n": False, "d": None, "c": True, "k": ["b", "a"], "b": "a"},    # bridge before the embedding rule
                {"e": False, "n": False, "d": None, "c": True, "k": ["a"], "b": "a"},         # no bridge at 30%: embedding rule
                {"e": False, "n": False, "d": None, "c": False, "k": ["b", "a"], "b": None},  # small AI, truth among the candidates
                {"e": False, "n": False, "d": None, "c": False, "k": ["b", "c"], "b": None}]  # small AI, truth missing: a person
        f = C.flow(items, recs, 0.3)
        self.assertEqual(f["count"], {"exact": 1, "normalize": 1, "bridge": 1, "embedding": 1, "small_ai": 2})
        self.assertEqual((f["accuracy_upper_small_ai_perfect"], f["accuracy_lower_no_small_ai"]), (round(4 / 6, 4), round(3 / 6, 4)))
        self.assertEqual((f["needs_person_share"], f["wrong_auto_share"]), (round(1 / 6, 4), round(1 / 6, 4)))
        self.assertEqual(C.flow(items, recs, 0.0)["count"]["bridge"], 0)

    def test_cost_counts_only_terms_past_the_rules(self):
        r = C.rates()
        fl = {"share": {"exact": 0.5, "normalize": 0.5, "bridge": 0, "embedding": 0, "small_ai": 0}}
        self.assertEqual(float(C.cost(fl, r, 4)["usd_per_request"]), 0)
        fl = {"share": {"exact": 0, "normalize": 0, "bridge": 0, "embedding": 0, "small_ai": 1.0}}
        self.assertAlmostEqual(float(C.cost(fl, r, 0, terms=1)["usd_per_request"]), 750 * 1e-6 + 80 * 5e-6)


class SavedMeasurementTest(unittest.TestCase):
    def setUp(self):
        self.m = json.loads((HERE / "measurement.json").read_text(encoding="utf-8"))

    def test_result_json_is_reproducible(self):
        saved = json.loads((HERE / "result.json").read_text(encoding="utf-8"))
        self.assertEqual(json.loads(json.dumps(C.evaluate(self.m), ensure_ascii=False)), saved)

    def test_measurement_used_this_synthetic_data(self):
        expr, rows = T.build()
        by_key = {}
        for p, n in collections.Counter(p for r in rows for p in T.split_phrase(r["phrase"])).items():
            by_key.setdefault(T.normalize(p), []).append((-n, p))
        surface = [sorted(by_key[k])[0][1] for k in sorted(by_key)]
        self.assertEqual(hashlib.sha256("\n".join(surface).encode("utf-8")).hexdigest(), self.m["data"]["dictionary_sha256"])
        self.assertEqual([{k: t[k] for k in ("concept", "customer", "term", "kind")} for t in self.m["terms"]], T.internal_terms())

    def test_every_planned_configuration_was_recorded(self):
        ran = [k for k, v in self.m["models"].items() if "status" not in v]
        self.assertEqual(set(self.m["configs"]), {f"{a}|{b}|{c}" for a in ran for b in ("word", "sentence") for c in ("loose", "mid", "strict")})
        for c in self.m["configs"].values():
            self.assertEqual(len(c["terms"]), len(self.m["terms"]))
            self.assertEqual(c["cluster"]["expressions"], self.m["data"]["expressions"])

    def test_rule_stages_do_not_depend_on_the_model(self):
        first = [(t["e"], t["n"]) for t in next(iter(self.m["configs"].values()))["terms"]]
        for c in self.m["configs"].values():
            self.assertEqual([(t["e"], t["n"]) for t in c["terms"]], first)

    def test_no_host_paths(self):
        for name in ("measurement.json", "result.json"):
            self.assertNotIn("Users", (HERE / name).read_text(encoding="utf-8"))


if __name__ == "__main__":
    unittest.main()
