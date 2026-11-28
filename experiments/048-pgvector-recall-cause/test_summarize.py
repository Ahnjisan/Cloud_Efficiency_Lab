"""Checks for experiment 048 helpers and the saved measurement (no Docker needed)."""
from pathlib import Path
import json
import unittest

from probe import CONFIGS, EF_SEARCH, compare, parse_results
from summarize import evaluate, from_hist

HERE = Path(__file__).resolve().parent


class HelpersTest(unittest.TestCase):
    def test_parse_results(self):
        r = parse_results("7|{1,2,3}|{0.1,0.2,0.3}\n")
        self.assertEqual(r, {7: ([1, 2, 3], [0.1, 0.2, 0.3])})

    def test_compare_counts_overlap_and_other_cluster(self):
        ids = lambda start: [start + 200 * j for j in range(10)]          # ten ids in the same cluster (id % 200 is constant)
        truth = {1: (ids(1), [0.1] * 10), 2: (ids(2), [0.1] * 10), 3: (ids(3), [0.2] * 10)}
        got = {1: (ids(1), [0.1] * 10),                                   # perfect
               2: (ids(2)[:9] + [2 + 200 * 99], [0.1] * 9 + [0.11]),      # one true neighbour swapped for another of the same cluster
               3: (ids(5), [0.9] * 10)}                                   # everything from another cluster
        c = compare(truth, got)
        self.assertEqual((c["overlap_hist"][10], c["overlap_hist"][9], c["overlap_hist"][0]), (1, 1, 1))
        self.assertEqual((c["queries_all_results_in_other_cluster"], c["results_in_other_cluster"], c["queries_with_fewer_than_k_results"]), (1, 10, 0))

    def test_from_hist(self):
        h = [10, 0, 0, 0, 0, 0, 0, 0, 0, 20, 70]                          # 100 queries: 10 total misses, 20 with nine of ten
        r = from_hist(h)
        self.assertEqual(r["recall"], round(1 - (100 + 20) / 1000, 4))
        self.assertEqual(r["zero_overlap_queries"], 10)
        self.assertEqual(r["deficit_share_from_zero_overlap"], round(100 / 120, 4))
        self.assertEqual(r["recall_excluding_zero_overlap"], round((20 * 9 + 70 * 10) / 900, 4))

    def test_missing_steps_give_no_verdict(self):
        self.assertTrue(all(v["result"] is None for v in evaluate({})["hypotheses"].values()))


class SavedMeasurementTest(unittest.TestCase):
    def setUp(self):
        self.m = json.loads((HERE / "measurement.json").read_text(encoding="utf-8"))

    def test_result_json_is_reproducible(self):
        saved = json.loads((HERE / "result.json").read_text(encoding="utf-8"))
        self.assertEqual(json.loads(json.dumps(evaluate(self.m), ensure_ascii=False)), saved)

    def test_every_planned_configuration_was_recorded(self):
        for dataset, configs in CONFIGS.items():
            got = self.m[dataset]["configs"]
            self.assertEqual(set(got), {c[0] for c in configs})
            for label, c in got.items():
                if "status" not in c:
                    self.assertEqual(set(c["search"]), {str(e) for e in EF_SEARCH})
                    self.assertTrue(c["plan_uses_hnsw"], label)
                    self.assertTrue(all(sum(s["overlap_hist"]) == 1000 for s in c["search"].values()))

    def test_same_vectors_as_047(self):
        self.assertEqual(self.m["cluster"]["same_truth_as_047"], 1.0)

    def test_cleanup_left_nothing_and_no_host_paths(self):
        self.assertEqual(self.m["cleanup"]["left"], [])
        self.assertNotIn("Users", (HERE / "measurement.json").read_text(encoding="utf-8"))


if __name__ == "__main__":
    unittest.main()
