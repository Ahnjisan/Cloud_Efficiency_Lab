"""Stage 0 tests. No LLM, no database. With the PoC checkout in LAB057_POC, sample.json is also rebuilt and compared."""
from collections import Counter
from pathlib import Path
import json
import os
import unittest

import sample as S

HERE = Path(__file__).resolve().parent
DATA = json.loads((HERE / "sample.json").read_text(encoding="utf-8"))


def spec(rows, spec_id="X_1", kind="scalar"):
    return S.Spec(spec_id, "x", kind, [(f"i{n}", v) for n, v in enumerate(rows)])


class Reading(unittest.TestCase):
    def test_units_are_compared_as_quantities(self):
        s = spec(["55mV", "0.2V", "1V @ 100mA(통상)"])
        self.assertEqual(s.answer("ge", "값", ["0.2V"]), ["i1", "i2"])
        self.assertEqual(s.answer("lt", "값", ["0.2V"]), ["i0"])

    def test_boundary_belongs_to_ge_and_le_but_not_gt_and_lt(self):
        s = spec(["1A", "2A", "3A"])
        self.assertEqual([s.answer(k, "값", ["2A"]) for k in ("ge", "gt", "le", "lt", "eq")], [["i1", "i2"], ["i2"], ["i0", "i1"], ["i0"], ["i1"]])

    def test_between_and_list(self):
        s = spec(["1A", "2A", "3A", "4A"])
        self.assertEqual(s.answer("between", "값", ["2A", "3A"]), ["i1", "i2"])
        self.assertEqual(s.answer("in", "값", ["1A", "4A"]), ["i0", "i3"])

    def test_ranges(self):
        s = spec(["-40°C ~ 85°C(TA)", "0...70°C", "-40...125°C"], kind="range")
        self.assertEqual(s.answer("contains", "구간", ["85°C"]), ["i0", "i2"])
        self.assertEqual(s.answer("eq", "구간", ["-40°C", "85°C"]), ["i0"])
        self.assertEqual(s.answer("le", "하한", ["-40°C"]), ["i0", "i2"])

    def test_unclear_values_make_the_condition_unusable(self):
        self.assertIsNone(spec(["0.1A", "120...170mA", "0.15A"]).answer("ge", "값", ["0.15A"]))        # half of the interval
        self.assertEqual(spec(["0.1A", "120...170mA", "0.2A"]).answer("ge", "값", ["0.2A"]), ["i2"])   # clear either way
        self.assertIsNone(spec(["A/D 12/2x10b", "A/D 2x8b", "A/D 5x8b"], "DigiKey_519", "composite").answer("eq", "A/D 개수", ["2"]))

    def test_k_as_1000_or_1024(self):
        s = spec(["1K x 8", "1000 x 8", "1024 x 8", "64 x 8"], "DigiKey_156", "composite")
        self.assertIsNone(s.answer("ge", "주소 수", ["1024"]))
        self.assertEqual(s.answer("le", "주소 수", ["64"]), ["i3"])

    def test_composite_targets(self):
        s = spec(["3.5KB(2K x 14)", "4KB(4K x 8)", "4KB(2K x 16)", "-"], "DigiKey_155", "composite")
        self.assertEqual(s.answer("eq", "전체 용량", ["4KB"]), ["i1", "i2"])
        self.assertEqual(s.answer("eq", "주소 수", ["2K"]), ["i0", "i2"])
        self.assertEqual(s.answer("ge", "비트 폭", ["14"]), ["i0", "i2"])

    def test_psrr_span_follows_the_reviewer(self):
        s = spec(["80dB ~ 65dB(120Hz)", "65dB ~ 40dB(100Hz ~ 1MHz)", "65dB(1kHz)", "70dB(1kHz)", "68dB ~ 45db(1kHz)"], "DigiKey_2064", "mixed")
        self.assertEqual(s.answer("eq", "값", ["65dB"]), ["i0", "i1", "i2", "i4"])
        self.assertEqual(s.answer("in", "값", ["40dB", "70dB"]), ["i0", "i1", "i3"])
        self.assertEqual(s.answer("between", "값", ["65dB", "80dB"]), ["i0", "i2", "i3"])

    def test_descending_range_is_unclear_elsewhere(self):
        self.assertIsNone(spec(["80dB ~ 65dB", "70dB"]).answer("eq", "값", ["70dB"]))

    def test_unknown_unit_is_an_error_not_a_guess(self):
        with self.assertRaises(ValueError):
            S.factor("furlong", 1000)


class Sample(unittest.TestCase):
    def test_sizes(self):
        self.assertEqual(DATA["input_counts"], {"schemas": 108, "types": {"scalar": 78, "composite": 8, "range": 11, "mixed": 9, "multi_value": 2}, "items": 400})
        self.assertEqual(sum(s["type"] == "scalar" for s in DATA["specs"]), 20)
        self.assertEqual(len(DATA["specs"]), 40)
        self.assertFalse({s["spec_id"] for s in DATA["specs"]} & {s["spec_id"] for s in DATA["pilot"]})
        k = DATA["skipped"]
        self.assertEqual(k["under_5_values"] + len(k["several_values_per_item"]) + sum(DATA["frame"].values()), 108)

    def test_every_spec_has_three_kinds_of_four_usable_conditions(self):
        for s in DATA["specs"] + DATA["pilot"]:
            self.assertEqual(sorted(Counter(c["kind"] for c in s["conditions"]).values()), [4, 4, 4], s["spec_id"])
            self.assertEqual(len({(c["context"], c["request_value"]) for c in s["conditions"]}), 12)
            for c in s["conditions"]:
                self.assertTrue(0 < len(c["answer"]) < s["items"], c["id"])
                self.assertEqual(c["answer_items"], len(set(c["answer"])))

    @unittest.skipUnless(os.environ.get("LAB057_POC"), "set LAB057_POC to the PoC checkout")
    def test_rebuild(self):
        self.assertEqual(json.loads(json.dumps(S.build(os.environ["LAB057_POC"]))), DATA)


if __name__ == "__main__":
    unittest.main()
