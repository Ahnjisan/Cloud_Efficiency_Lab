"""Checks for the shared procurement-agent call-flow model (experiments 042-046)."""
from decimal import Decimal as D
import unittest

from procurement_agent import A, LIGHT, PREFIX, TOP, Agent, Sim, model_rates, simulate, tok, vendor_rows, vendor_tokens


class RatesTest(unittest.TestCase):
    def test_rates_and_cache_minimums(self):
        r = model_rates()
        self.assertEqual(r[LIGHT]["in"] * 10 ** 6, D("1.0"))
        self.assertEqual(r[LIGHT]["out"] * 10 ** 6, D("5.0"))
        self.assertEqual(r[TOP]["in"] * 10 ** 6, D("3.00"))
        self.assertEqual(r[TOP]["cache_read"] * 10 ** 6, D("0.30"))
        self.assertEqual((r[LIGHT]["min_cache"], r[TOP]["min_cache"]), (4096, 1024))


class TokensTest(unittest.TestCase):
    def test_token_estimate_and_seeded_rows(self):
        self.assertEqual(tok("abcdefg"), 2)
        self.assertEqual(tok("한글"), 2)
        self.assertEqual(vendor_rows(5), vendor_rows(5))
        self.assertLess(vendor_tokens(10), vendor_tokens(50))


class FlowTest(unittest.TestCase):
    def test_single_agent_accumulates_like_032(self):
        s = simulate("single", 50, "result_id")
        inputs = [c["input"] for c in s.calls]
        self.assertEqual(len(inputs), 8)
        self.assertEqual(inputs[0], PREFIX["single"] + A["user"])
        self.assertEqual(inputs[1], inputs[0] + A["tool_call_out"] + A["r_terms"])
        self.assertTrue(all(a < b for a, b in zip(inputs, inputs[1:])))

    def test_tree_call_counts(self):
        s = simulate("tree", 50, "summary")
        by = {}
        for c in s.calls:
            by[c["agent"]] = by.get(c["agent"], 0) + 1
        self.assertEqual(by, {"orchestrator": 4, "analysis": 3, "search": 5, "partner": 2, "external": 2, "quote": 2, "rfq": 2})

    def test_result_id_hides_list_size(self):
        self.assertEqual(simulate("tree", 10, "result_id").total(), simulate("tree", 200, "result_id").total())
        self.assertLess(simulate("tree", 200, "summary").total(), simulate("tree", 200, "full").total())

    def test_rule_path_skips_analysis(self):
        s = simulate("tree", 50, "summary", rule=True)
        self.assertEqual(len(s.calls), 16)
        self.assertFalse(any(c["agent"] == "analysis" for c in s.calls))

    def test_retry_adds_quote_branch_only(self):
        a, b = simulate("tree", 50, "summary"), simulate("tree", 50, "summary", retries=1)
        self.assertEqual(len(b.calls) - len(a.calls), 6)


class CacheTest(unittest.TestCase):
    def setUp(self):
        self.rates = model_rates()

    def test_below_minimum_is_not_cached(self):
        s = simulate("tree", 10, "summary", cache=True, rates=self.rates)
        self.assertEqual(s.tokens("cache_write") + s.tokens("cache_read"), 0)

    def test_tokens_are_conserved_and_read_needs_exact_prefix(self):
        sim = Sim(self.rates, cache=True)
        a = Agent(sim, "single", 5000)
        a.add("human", 100)
        a.call(50)
        a.call(50)
        first, second = sim.calls
        self.assertEqual((first["cache_read"], first["cache_write"]), (0, 5100))
        self.assertEqual((second["cache_read"], second["cache_write"]), (5100, 50))
        a.msgs[0] = ("changed", 100, "human")          # prefix changed -> only the unchanged part can be read: none here
        a.call(50)
        self.assertEqual(sim.calls[2]["cache_read"], 0)

    def test_summarize_runs_every_call_once_over_keep(self):
        s = simulate("tree", 50, "summary", turns=5, policy="summarize", rates=self.rates)
        per_turn = [sum(1 for c in s.calls if c["turn"] == t and c["kind"] == "summary") for t in range(1, 6)]
        self.assertEqual(per_turn, [0, 0, 2, 4, 4])

    def test_clear_replaces_old_tool_results(self):
        none = simulate("tree", 50, "full", turns=4, rates=self.rates)
        clear = simulate("tree", 50, "full", turns=4, policy="clear", rates=self.rates)
        orch = lambda s: sum(c["input"] for c in s.calls if c["agent"] == "orchestrator")
        self.assertLess(orch(clear), orch(none))


if __name__ == "__main__":
    unittest.main()
