import time
import unittest

import stores


class Memory:
    def __init__(self):
        self.d = {}

    def get(self, k):
        return self.d.get(k)

    def set(self, k, v):
        self.d[k] = v

    def clear(self):
        self.d.clear()


class Off(Memory):
    def get(self, k):
        return None

    def set(self, k, v):
        pass


def request(value, key=("value", "ge", 1), spec="S1"):
    call = {"seconds": 1.0, "usd": 0.5, "usd_plain": 1.0}
    return {"spec": {"spec_id": spec, "spec_name": "Speed"}, "c": {"context": "", "request_value": f"{value}V 이상"}, "normal": f"Speed {value}V 이상", "key": key,
            "query": ("WHERE n >= $x LIMIT 100", {"x": value}), "calls": {"analysis": call, "normalize": call, "key": call, "query": call}}


def neo(query, params):
    return [f"i{n}" for n in range(6) if n >= params["x"]]


def build(kind=Memory, **o):
    return stores.methods(kind(), kind(), kind(), **o)


class Methods(unittest.TestCase):
    def test_what_each_method_skips(self):
        expected = {"n": ((1, 0, 1), (1, 0, 1), (1, 0, 1)), "T": ((0, 1, 1), (0, 1, 0), (0, 1, 0)), "Q": ((1, 0, 1), (1, 0, 1), (0, 0, 0)), "R": ((1, 0, 1), (1, 0, 1), (0, 0, 0))}
        for name, m in build().items():
            for value, calls in zip((2, 4, 4), expected[name[0]]):
                r = m.handle(request(value), neo)
                self.assertEqual((name, tuple(r["calls"].values()), r["items"]), (name, (1, *calls), neo("", {"x": value})))
            self.assertEqual(m.changed, 0)

    def test_only_saved_results_skip_neo4j(self):
        for name, m in build().items():
            asked = []
            for _ in range(2):
                m.handle(request(2), lambda q, p: asked.append(1) or neo(q, p))
            self.assertEqual(len(asked), 1 if name[0] == "R" else 2, name)

    def test_search_time_is_recorded_for_every_method_that_searches(self):
        def slow(q, p):
            time.sleep(0.002)
            return neo(q, p)
        for name, m in build().items():
            m.handle(request(2), slow)
            self.assertEqual(m.handle(request(2), slow)["neo"] > 0, name[0] != "R", name)

    def test_other_wording_is_another_condition(self):
        for name, m in build().items():
            m.handle(request(2), neo)
            self.assertEqual(m.handle({**request(2), "wording": 1}, neo)["calls"]["query"], 0 if name[0] == "T" else 1, name)

    def test_store_that_is_off_behaves_like_saving_nothing(self):
        for name, m in build(Off).items():
            for value in (2, 2, 4):
                r = m.handle(request(value), neo)
                self.assertEqual((r["calls"]["query"], r["calls"]["normalize"] + r["calls"]["key"], r["items"]), (1, 1, neo("", {"x": value})), name)

    def test_new_day_empties_only_the_daily_stores(self):
        for name, m in build().items():
            m.handle(request(2), neo)
            m.new_day()
            self.assertEqual(m.handle(request(2), neo)["calls"]["query"], int(name == "none" or name.endswith("daily")), name)

    def test_new_version_never_gets_an_old_entry(self):
        for versioned in (True, False):
            for name, m in build(versioned=versioned).items():
                m.handle(request(2), neo)
                m.schema = "v2"
                m.handle(request(2), neo)
                self.assertEqual(m.stale > 0, not versioned and name != "none", name)       # without versions in the key it must be noticed

    def test_new_parts_data_drops_saved_results(self):
        m = build()["R/postgres"]
        m.handle(request(2), neo)
        m.data = "d2"
        self.assertEqual((m.handle(request(2), neo)["from"], m.stale), ("new", 0))

    def test_failed_query_is_not_saved(self):
        m = build()["Q/postgres"]
        self.assertIsNone(m.handle(request(2), lambda q, p: None)["items"])
        self.assertEqual(m.handle(request(2), neo)["calls"]["query"], 1)

    def test_changed_content_is_noticed(self):
        m = build()["Q/postgres"]
        m.handle(request(2), neo)
        for k, v in m.by_text.d.items():
            m.by_text.d[k] = v.replace(">=", ">")
        m.handle(request(2), neo)
        self.assertEqual(m.changed, 1)


if __name__ == "__main__":
    unittest.main()
