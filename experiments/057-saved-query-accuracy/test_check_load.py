"""The load check must notice planted errors. No LLM, no database."""
import unittest

import check_load as C


def item(raw, *pairs):
    return [{"l": "SpecValue", "p": {"rawValue": raw}}] + [
        {"l": "NumericElement", "p": {"raw_number": r, "ordinal": i, **({} if n is None else {"normalized_value": n})}} for i, (r, n) in enumerate(pairs, 1)]


ROWS = [("a", "250mA"), ("b", "1A"), ("c", "2A"), ("d", "-")]
GOOD = {"a": item("250mA", (250, 0.25)), "b": item("1A", (1, 1)), "c": item("2A", (2, 2))}


def problems(graph, rows=ROWS, spec_id="X_1", kind="scalar"):
    return C.check_spec(spec_id, kind, rows, graph)["problems"]


class Planted(unittest.TestCase):
    def test_good_load_passes(self):
        self.assertEqual(problems(GOOD), {})

    def test_missing_item(self):
        self.assertEqual(problems({k: v for k, v in GOOD.items() if k != "b"}), {"link": 1})

    def test_changed_text(self):
        self.assertEqual(problems({**GOOD, "b": item("1 A", (1, 1))}), {"link": 1})

    def test_wrong_conversion(self):
        self.assertEqual(problems({**GOOD, "a": item("250mA", (250, 250))}), {"scaled": 1})

    def test_wrong_number(self):
        self.assertEqual(problems({**GOOD, "c": item("2A", (3, 3))}), {"as_is": 1, "scaled": 1})

    def test_some_items_not_normalized(self):
        self.assertEqual(problems({**GOOD, "a": item("250mA", (250, None))}), {"uneven": 1})

    def test_nothing_normalized_is_fine_only_with_one_unit(self):
        none = {"a": item("250mA", (250, None)), "b": item("1A", (1, None)), "c": item("2A", (2, None))}
        self.assertEqual(problems(none), {"uneven": 3})
        self.assertEqual(problems({"a": item("4", (4, None)), "b": item("8", (8, None))}, [("a", "4"), ("b", "8")]), {})

    def test_range_with_a_lost_end(self):
        rows = [("a", "1.8V ~ 5.5V"), ("b", "2V ~ 5V")]
        good = {"a": item("1.8V ~ 5.5V", (1.8, 1.8), (5.5, 5.5)), "b": item("2V ~ 5V", (2, 2), (5, 5))}
        self.assertEqual(problems(good, rows, kind="range"), {})
        self.assertEqual(problems({**good, "b": item("2V ~ 5V", (2, 2))}, rows, kind="range"), {"as_is": 1, "uneven": 1})


if __name__ == "__main__":
    unittest.main()
