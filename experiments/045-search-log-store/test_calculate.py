"""Checks for experiment 045."""
from decimal import Decimal as D
from pathlib import Path
import json
import unittest

import calculate as c


class Test045(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.rates = c.rates()
        cls.r = c.evaluate()

    def test_vector_size(self):
        self.assertEqual(c.vector_gb(10_000), D(10_000 * 5 * 1024 * 4) * D("1.5") / D(1024 ** 3))

    def test_serverless_minimum_ocu(self):
        x = c.costs(self.rates, 10_000, 1, 30, D(30))
        self.assertEqual(x["E2"]["fixed"], 4 * D("0.293") * 730)
        self.assertEqual(x["E1"]["fixed"], 2 * D("0.293") * 730)

    def test_pgvector_upgrade_only_when_index_exceeds_half_of_ram(self):
        self.assertEqual(c.costs(self.rates, 10_000, 1, 30, D(30))["A"]["fixed"], 0)
        self.assertEqual(c.costs(self.rates, 100_000, 1, 30, D(30))["A"]["fixed"], (D("0.2344") - D("0.102")) * 730)

    def test_cloudwatch_ingest_is_usage(self):
        self.assertEqual(c.costs(self.rates, 10_000, 5, 30, D(0))["A"]["usage"], D(150) * D("0.76"))

    def test_breakeven_makes_costs_equal(self):
        x = c.breakeven_log_gb_day(self.rates, 10_000, 30, D(30), "A", "B")
        at = c.costs(self.rates, 10_000, x, 30, D(30))
        self.assertAlmostEqual(float(at["A"]["total"]), float(at["B"]["total"]), places=6)

    def test_result_json_is_reproducible(self):
        saved = json.loads((Path(__file__).resolve().parent / "result.json").read_text(encoding="utf-8"))
        self.assertEqual(json.loads(json.dumps(self.r, ensure_ascii=False)), saved)


if __name__ == "__main__":
    unittest.main()
