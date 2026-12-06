"""Checks for experiment 055."""
from pathlib import Path
import json
import re
import unittest

import calculate as c

HERE = Path(__file__).resolve().parent


class Test055(unittest.TestCase):
    def test_main_block_end(self):
        self.assertEqual(c.main_block_end([1, 2, 5, 40, 41]), 5)
        self.assertIsNone(c.main_block_end([]))

    def test_agg(self):
        self.assertEqual(c.agg([1, None, 3]), {"n": 2, "mean": 2.0, "min": 1, "max": 3})

    def test_no_nat_gateway_and_spot_group(self):
        text = (HERE / "cluster.yaml").read_text(encoding="utf-8")
        self.assertIn("nat: {gateway: Disable}", text)
        self.assertIn("spot: true", text)

    def test_measurement_has_no_private_identifiers(self):
        for name in ("measurement.json", "result.json"):
            text = (HERE / name).read_text(encoding="utf-8")
            self.assertIsNone(re.search(r"(?<![0-9])[0-9]{12}(?![0-9])", text), name)
            self.assertIsNone(re.search(r"i-[0-9a-f]{8,17}", text), name)
            self.assertNotIn("ip-192", text)
            self.assertNotIn("Users", text)

    def test_result_json_is_reproducible(self):
        saved = json.loads((HERE / "result.json").read_text(encoding="utf-8"))
        self.assertEqual(json.loads(json.dumps(c.evaluate(), ensure_ascii=False)), saved)


if __name__ == "__main__":
    unittest.main()
