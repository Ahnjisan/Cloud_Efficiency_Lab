"""Checks for experiment 046."""
from decimal import Decimal as D
from pathlib import Path
import json
import unittest

import calculate as c


class Test046(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.rates = c.rates()
        cls.r = c.evaluate()

    def test_breakeven_matches_028(self):
        self.assertEqual(c.breakeven_gb(self.rates, 1, 2).quantize(D("0.1")), D("387.3"))
        self.assertEqual(c.breakeven_gb(self.rates, 2, 1).quantize(D("0.1")), D("387.3"))

    def test_traffic_is_conserved_across_configs(self):
        tr, _ = c.traffic("medium")
        total = sum(tr.values())
        for cfg in c.CONFIGS:
            n = c.network(self.rates, cfg, 1, tr)
            self.assertEqual(n["nat_gb"] + n["endpoint_gb"] + n["gateway_gb"], total)

    def test_gateway_endpoint_takes_s3_and_ecr_layers(self):
        tr, _ = c.traffic("large")
        self.assertEqual(c.network(self.rates, "B", 1, tr)["gateway_gb"], tr["s3"] + tr["ecr_layers"])
        self.assertEqual(c.network(self.rates, "A", 1, tr)["gateway_gb"], 0)

    def test_fixed_network_cost(self):
        tr, _ = c.traffic("small")
        self.assertEqual(c.network(self.rates, "C", 2, tr)["fixed"], 2 * 730 * (D("0.059") + D("0.005")) + 5 * 2 * 730 * D("0.013"))

    def test_spot_mix_nodes(self):
        p = c.platform(self.rates, 1, True, D("0.60"))
        self.assertEqual(p["nodes"], D("0.1003") * 730 * (1 + 2 * D("0.4")))

    def test_internet_traffic_always_uses_nat(self):
        tr, _ = c.traffic("small")
        self.assertEqual(c.network(self.rates, "D", 1, tr)["nat_gb"], c.INTERNET_GB)

    def test_result_json_is_reproducible(self):
        saved = json.loads((Path(__file__).resolve().parent / "result.json").read_text(encoding="utf-8"))
        self.assertEqual(json.loads(json.dumps(self.r, ensure_ascii=False)), saved)


if __name__ == "__main__":
    unittest.main()
