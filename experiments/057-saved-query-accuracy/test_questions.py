import json
import types
import unittest

import questions as Q


class Questions(unittest.TestCase):
    def test_agreement(self):
        same = Q.agreement([["a", "b"], ["a", "b"]], str)
        self.assertEqual(sum(same) / len(same), 1)
        half = Q.agreement([["a", "b"], ["a", "c"]], str)
        self.assertEqual(sum(half) / len(half), 0.5)

    def test_run_that_failed_counts_as_not_the_same(self):
        self.assertEqual(Q.agreement([["a"], None], str), [False])

    def test_only_the_model_call_is_swapped(self):
        space = {"openai_json": lambda p, m: 1 / 0, "json": json}
        exec("def parse_request(text, model):\n    return openai_json('PROMPT ' + text, model)", space)
        self.assertEqual(Q.parse(types.SimpleNamespace(parse_request=space["parse_request"]), lambda p, m: p, "x"), "PROMPT x")


if __name__ == "__main__":
    unittest.main()
