"""Checks for experiment 056: call counting, cost, saved results and privacy (no Docker needed)."""
from decimal import Decimal as D
from pathlib import Path
import json
import random
import re
import unittest

import measure as M
import posthoc_scale as P
import simulate as S

HERE = Path(__file__).resolve().parent
RESULT = json.loads((HERE / "result.json").read_text(encoding="utf-8"))
MEASURED = json.loads((HERE / "measurement.json").read_text(encoding="utf-8"))


def calls(r):
    return {m: len(v["live"]) + len(v["morning"]) for m, v in r.items()}


class HandExampleTest(unittest.TestCase):
    """Two days, two specs per question, one key prepared in the morning."""
    a, b, c = (0, 0), (1, 0), (2, 0)

    def test_without_schema_change(self):
        # day 1: ab, ab / day 2: ab, ac. Prepared key: a
        r = S.replay([[[self.a, self.b], [self.a, self.b]], [[self.a, self.b], [self.a, self.c]]], [self.a])
        # A 8 lookups; B 2 + 3; C1 (1 + 1) + (1 + 2); C2 1 once + 1 + 2; D 2 + 1
        self.assertEqual(calls(r), {"A": 8, "B": 5, "C1": 5, "C2": 4, "D": 3})
        self.assertEqual({m: v["hits"] for m, v in r.items()}, {"A": 0, "B": 3, "C1": 5, "C2": 5, "D": 5})

    def test_schema_change_empties_the_table_and_rebuilds_the_file(self):
        day = [[self.a, self.b]]
        self.assertEqual(calls(S.replay([day, day], [self.a], 1)), {"A": 4, "B": 4, "C1": 4, "C2": 4, "D": 4})
        self.assertEqual(calls(S.replay([day, day, day], [self.a], 2)), {"A": 6, "B": 6, "C1": 6, "C2": 5, "D": 4})

    def test_unused_prepared_key_is_a_wasted_call(self):
        r = calls(S.replay([[[self.a, self.b]]], [self.c]))
        self.assertEqual((r["B"], r["C1"], r["C2"], r["D"]), (2, 3, 3, 2))

    def test_condition_kind_and_ties(self):
        table = S.key_table([[0, 1]], 2)
        self.assertEqual(table[0][1], [(0, 1), (1, 1)])
        self.assertEqual(S.top_keys([[self.b, self.a], [self.c, self.a]], 2), [self.a, self.b])


class OrderTest(unittest.TestCase):
    def test_every_run_c1_not_below_b_and_d_not_above_b_or_c2(self):
        rng = random.Random(1)
        for kinds in S.KINDS:
            table = S.key_table(S.INPUTS["questions"], kinds)
            for change in (0, 1, 5):
                for _ in range(20):
                    r = S.replay([S.draw(rng, 20, table) for _ in range(9)], S.top_keys(S.draw(rng, 40, table)), change)
                    g = calls(r)
                    self.assertGreaterEqual(g["C1"], g["B"])
                    self.assertLessEqual(g["D"], g["B"])
                    self.assertLessEqual(g["D"], g["C2"])
                    self.assertLessEqual(len(r["C1"]["live"]), len(r["B"]["live"]))    # C1 only moves work to the morning
                    for v in r.values():
                        self.assertEqual(v["hits"] + len(v["live"]), 900)

    def test_saved_conditions_keep_the_order(self):
        self.assertEqual(len(RESULT["conditions"]), 36)
        for c in RESULT["conditions"].values():
            g = {m: v["generation_calls"] for m, v in c["methods"].items()}
            self.assertGreaterEqual(g["C1"], g["B"])
            self.assertLessEqual(g["D"], min(g["B"], g["C2"]))


class CostTest(unittest.TestCase):
    def test_cost_of_one_reused_lookup(self):
        tiny = {"questions": [[0]], "schema_tokens": [900], "instruction_tokens": 100, "mean_lookup_seconds": 1}
        m = S.simulate((1000, 1, 1, 0), 1, tiny)["methods"]
        one = 1000 * D("0.10") / 10 ** 6 + 250 * D("0.50") / 10 ** 6
        self.assertEqual(D(m["A"]["generation_usd"]), (1000 * one).quantize(D("0.0001")))
        self.assertEqual(m["D"]["generation_calls"], 1)
        self.assertEqual(m["D"]["all_llm_calls_cut_vs_A"], 0.4995)       # normalization is never saved: at most half


class ScaleTest(unittest.TestCase):
    """Post-hoc: assumed catalogue sizes and skew."""

    def test_saved_and_never_reused_by_hand(self):
        a, b, c = (0, 0), (1, 0), (2, 0)
        # day 1: ab, ab / day 2: ab, ac. Prepared key: c
        days = [[[a, b], [a, b]], [[a, b], [a, c]]]
        # B: day 1 ab (all reused), day 2 abc (b and c once). C2: day 1 abc (c unused), day 2 abc (b once). D: abc (c once)
        self.assertEqual(P.stored(days, [c]), {"B": (5, 2, 3), "C2": (6, 2, 3), "D": (3, 1, 3)})

    def test_questions_have_five_different_specs(self):
        cum = list(P.accumulate((i + 1) ** -1.0 for i in range(100)))
        for q in P.draw(random.Random(1), 200, cum, 2):
            self.assertEqual((len({s for s, _ in q}), len({k for _, k in q})), (5, 1))

    def test_formula_and_boundary(self):
        self.assertAlmostEqual(P.expected_reuse(2, 0, 10, 1), 1 - 2 * (1 - 0.5 ** 10) / 10)    # two equal keys, 10 lookups
        saved = json.loads((HERE / "result_posthoc_scale.json").read_text(encoding="utf-8"))
        for c in saved["conditions"].values():
            self.assertLess(abs(c["methods"]["D"]["reuse_rate"] - c["formula_reuse_D"]), 0.02)
        n = saved["boundary"]["uniform"]["most_specs_D_9_days"]
        self.assertGreaterEqual(P.expected_reuse(n, 0, 900, 2), P.MIN_REUSE)
        self.assertLess(P.expected_reuse(n + 1, 0, 900, 2), P.MIN_REUSE)

    def test_result_is_reproducible(self):
        saved = json.loads((HERE / "result_posthoc_scale.json").read_text(encoding="utf-8"))
        self.assertEqual(json.loads(json.dumps(P.evaluate())), saved)

    def test_verdicts_are_unchanged(self):
        self.assertEqual([RESULT["hypotheses"][k]["result"] for k in sorted(RESULT["hypotheses"])], [True, False, False, True])


class SavedFilesTest(unittest.TestCase):
    def test_result_json_is_reproducible(self):
        self.assertEqual(json.loads(json.dumps(S.evaluate(), ensure_ascii=False)), RESULT)

    def test_input_facts(self):
        q = S.INPUTS["questions"]
        self.assertEqual((len(q), {len(set(x)) for x in q}, len({s for x in q for s in x})), (82, {5}, 96))
        self.assertEqual(len(S.INPUTS["schema_tokens"]), 96)
        self.assertEqual(round(S.INPUTS["mean_lookup_seconds"], 2), 13.56)

    def test_measurement_is_complete_and_cleaned_up(self):
        for store in ("valkey", "postgres"):
            s = MEASURED["stores"][store]
            self.assertTrue(s["cleanup"]["container_removed"] and s["cleanup"]["volume_removed"])
            self.assertNotIn("NOT", s["cleanup"]["image"])
            for size in M.SIZES:
                r = s["sizes"][str(size)]
                self.assertEqual([(x["lookups"], x["wrong_or_missing_values"]) for x in r["runs"]], [(5000, 0)] * 3)
                self.assertEqual(r["keys_before_restart"], size)

    def test_measured_values_are_about_1_kb(self):
        self.assertEqual({len(M.value(i)) for i in range(20)}, {M.VALUE_BYTES})
        self.assertEqual(len({M.key(i) for i in range(10_000)}), 10_000)

    def test_no_personal_paths_or_names(self):
        self.assertEqual(set(S.INPUTS), {"questions", "schema_tokens", "instruction_tokens", "mean_lookup_seconds"})
        self.assertTrue(all(type(x) is int for q in S.INPUTS["questions"] for x in q))
        self.assertTrue(all(type(x) is int for x in S.INPUTS["schema_tokens"]))
        for f in HERE.iterdir():
            if f.is_file():
                text = f.read_text(encoding="utf-8")
                self.assertIsNone(re.search(r"[A-Za-z]:[\\/]+Users|/c/[U]sers|/home/\w|App[D]ata", text), f.name)
                self.assertNotIn("spec_" + "name", text, f.name)
                self.assertIsNone(re.search(r"github\.com", text), f.name)
        for name in ("inputs.json", "measurement.json", "measurement_posthoc.json", "result.json", "result_posthoc_scale.json"):      # numbers and English field names only
            self.assertTrue((HERE / name).read_text(encoding="utf-8").isascii(), name)


if __name__ == "__main__":
    unittest.main()
