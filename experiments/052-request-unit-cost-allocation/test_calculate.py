"""Checks for experiment 052."""
from decimal import Decimal as D
from pathlib import Path
import json
import random
import unittest

import calculate as c


class Test052(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.inp = c.base_inputs()
        cls.r = c.evaluate()

    def test_inputs_match_046_and_shared_model(self):
        self.assertEqual(self.inp["fixed_month_usd"], D("448.15"))
        self.assertEqual(self.inp["llm_per_request"].quantize(D("0.000001")), D("0.188208"))
        self.assertEqual(self.inp["variable_infra_per_request"], D("123.85") / (200 * 22))

    def test_calendar(self):
        self.assertEqual(len(c.WEEKDAYS), 23)

    def test_poisson_mean(self):
        rng = random.Random(1)
        xs = [c.poisson(rng, 100) for _ in range(3000)]
        self.assertAlmostEqual(sum(xs) / len(xs), 100, delta=1.0)

    def test_methods_conserve_cost(self):
        attempts = [10 if d in c.WEEKDAYS else 0 for d in range(c.DAYS)]
        success = [9 if d in c.WEEKDAYS else 0 for d in range(c.DAYS)]
        r = c.allocate(self.inp, attempts, success)
        unit_var = self.inp["llm_per_request"] + self.inp["variable_infra_per_request"]
        total = r["fixed_period"] + unit_var * sum(attempts)
        self.assertEqual(r["B"] * r["success"], total)                                   # B allocates everything
        self.assertEqual((r["C_variable"] + r["C_fixed_per_success"]) * r["success"], total)
        a_alloc = sum(v * s for v, s in zip(r["A_daily"], success) if v is not None)
        self.assertLess(a_alloc, total)                                                  # A drops weekend fixed cost
        self.assertEqual((total - a_alloc).quantize(D("0.0001")), (r["fixed_period"] / c.DAYS * 8).quantize(D("0.0001")))

    def test_zero_requests_undefined(self):
        zero = next(x for x in self.r["levels"] if x["level"] == 0)
        self.assertEqual(zero["B_undefined_months"], c.MONTHS)
        self.assertEqual(zero["A_weekday_undefined_days"], c.MONTHS * 23)

    def test_break_even(self):
        be = c.break_even_level(self.inp)
        fixed = self.inp["fixed_month_usd"] / c.DAYS_PER_730H * c.DAYS
        self.assertEqual((fixed / (be * 23 * D("0.98"))).quantize(D("0.0000001")),
                         (self.inp["llm_per_request"] / D("0.98")).quantize(D("0.0000001")))

    def test_result_json_is_reproducible(self):
        saved = json.loads((Path(__file__).resolve().parent / "result.json").read_text(encoding="utf-8"))
        self.assertEqual(json.loads(json.dumps(self.r, ensure_ascii=False)), saved)


if __name__ == "__main__":
    unittest.main()
