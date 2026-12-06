"""Checks for experiment 054."""
from pathlib import Path
import json
import unittest

import calculate as c

HERE = Path(__file__).resolve().parent


class Test054(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.m = c.load()
        cls.r = c.evaluate()

    def test_agg(self):
        self.assertEqual(c.agg([1, None, 3]), {"n": 2, "mean": 2.0, "median": 2.0, "min": 1, "max": 3})
        self.assertEqual(c.agg([None]), {"n": 0})

    def test_manifests_carry_toleration_placeholder(self):
        for name in ("base.yaml.tmpl", "job.yaml.tmpl"):
            text = (HERE / "k8s" / name).read_text(encoding="utf-8")
            self.assertEqual(text.count("tolerationSeconds: __TOL__"), 2, name)

    def test_node_object_was_kept(self):
        self.assertNotIn('"delete", "node"', (HERE / "measure.py").read_text(encoding="utf-8"))

    def test_every_reclaim_rep_restored_worker(self):
        for r in self.m["results"]:
            if r.get("part") == "A" and "error" not in r:
                self.assertTrue(r["worker_restored"], r["rep"])

    def test_no_checkpoint_job_restarts_from_zero(self):
        for r in self.m["results"]:
            if r.get("part") == "A" and "error" not in r:
                for name, j in r["jobs"].items():
                    if name.startswith("nockpt") and j.get("start_step") is not None:
                        self.assertEqual(j["start_step"], 0)

    def test_measurement_has_no_private_data(self):
        text = (HERE / "measurement.json").read_text(encoding="utf-8")
        self.assertNotIn("Users", text)
        self.assertNotIn("arn:aws", text)

    def test_result_json_is_reproducible(self):
        saved = json.loads((HERE / "result.json").read_text(encoding="utf-8"))
        self.assertEqual(json.loads(json.dumps(self.r, ensure_ascii=False)), saved)


if __name__ == "__main__":
    unittest.main()
