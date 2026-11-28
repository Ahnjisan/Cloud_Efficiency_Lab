"""Checks for experiment 047 helpers and the saved measurement (no Docker needed)."""
from pathlib import Path
import json
import unittest

from measure import parse_topk, percentiles, recall
from summarize import evaluate, median_run

HERE = Path(__file__).resolve().parent


class HelpersTest(unittest.TestCase):
    def test_percentiles(self):
        p = percentiles([float(x) for x in range(1, 101)])
        self.assertEqual((p["n"], p["p50_ms"], p["p95_ms"], p["p99_ms"]), (100, 51.0, 95.0, 99.0))

    def test_parse_and_recall(self):
        truth = parse_topk("1|{1,2,3,4,5,6,7,8,9,10}\n2|{11,12,13,14,15,16,17,18,19,20}\n")
        got = {1: [1, 2, 3, 4, 5, 6, 7, 8, 9, 99], 2: [11, 12, 13, 14, 15]}
        self.assertEqual(recall(truth, got), (9 + 5) / 20)
        self.assertEqual(recall(truth, truth), 1.0)

    def test_median_run(self):
        runs = [{"n": 10, "p50_ms": 1.0, "p95_ms": 5.0, "qps": 100.0}, {"n": 10, "p50_ms": 3.0, "p95_ms": 9.0, "qps": 80.0},
                {"n": 10, "p50_ms": 2.0, "p95_ms": 7.0, "qps": 90.0}]
        m = median_run(runs)
        self.assertEqual((m["p50_ms"], m["p95_ms"], m["p95_min_ms"], m["p95_max_ms"], m["repeats"]), (2.0, 7.0, 5.0, 9.0, 3))

    def test_missing_steps_give_no_verdict(self):
        h = evaluate({})["hypotheses"]
        self.assertTrue(all(v["result"] is None for v in h.values()))


class SavedMeasurementTest(unittest.TestCase):
    def setUp(self):
        self.m = json.loads((HERE / "measurement.json").read_text(encoding="utf-8"))

    def test_result_json_is_reproducible(self):
        saved = json.loads((HERE / "result.json").read_text(encoding="utf-8"))
        self.assertEqual(json.loads(json.dumps(evaluate(self.m), ensure_ascii=False)), saved)

    def test_same_parameters_on_both_engines(self):
        for n in (50000, 200000):
            pg, es = self.m.get(f"pg_{n}"), self.m.get(f"es_{n}")
            if pg and es:
                self.assertEqual(set(pg["latency"]["runs"]), set(es["latency"]["runs"]))
                self.assertEqual(set(pg["recall"]), set(es["recall"]))
                self.assertTrue(pg["latency"]["plan_uses_hnsw"])

    def test_cleanup_left_nothing(self):
        self.assertEqual(self.m["cleanup"]["left"], [])

    def test_no_host_identifiers(self):
        text = (HERE / "measurement.json").read_text(encoding="utf-8")
        self.assertNotIn("Users", text)


if __name__ == "__main__":
    unittest.main()
