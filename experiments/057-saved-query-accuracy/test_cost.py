import unittest

import cost


class Cost(unittest.TestCase):
    def test_mixture(self):
        self.assertEqual(cost.mixed_quantile([10, 20], [1], 0, 0.5), 10)
        self.assertEqual(cost.mixed_quantile([10, 20], [1], 0.6, 0.5), 1)

    def test_smallest_share(self):
        base = list(range(1, 101))                                       # median 50, wanted 47.5
        r = cost.smallest_share(base, base, [0.01])
        self.assertAlmostEqual(r["median"], 0.057, places=2)
        self.assertAlmostEqual(r["p95"], 0.5, places=1)

    def test_labels_are_the_fixed_ones(self):
        self.assertEqual([cost.label(x) for x in (0.10, 0.101, 0.30, 0.301, None)], ["도입 후보", "판단 보류", "판단 보류", "도입하지 않음", "도입하지 않음"])

    def test_cache_marker_is_removed(self):
        self.assertAlmostEqual(cost.plain({"input_tokens": 1e6, "cache_creation_input_tokens": 1e6, "cache_read_input_tokens": 1e6, "output_tokens": 1e6}), 0.8)


if __name__ == "__main__":
    unittest.main()
