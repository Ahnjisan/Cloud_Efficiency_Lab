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
            "query": ("WHERE n >= $x LIMIT 100", {"x": value}), "calls": {"normalize": call, "key": call, "query": call}}


def neo(query, params):
    return [f"i{n}" for n in range(6) if n >= params["x"]]


def build(kind=Memory, **o):
    return stores.methods(kind(), kind(), kind(), **o)


class Methods(unittest.TestCase):
    def test_what_each_method_skips(self):
        for name, first, other_value, same_again in (("S0", (1, 0, 1), (1, 0, 1), (1, 0, 1)), ("S1", (0, 1, 1), (0, 1, 0), (0, 1, 0)), ("S2", (0, 1, 1), (0, 1, 0), (0, 1, 0)),
                                                     ("S3", (0, 1, 1), (0, 1, 0), (0, 1, 0)), ("S4", (0, 1, 1), (0, 1, 0), (0, 1, 0)), ("S5", (0, 1, 1), (0, 1, 0), (0, 0, 0)),
                                                     ("S6", (1, 0, 1), (1, 0, 1), (0, 0, 0))):
            m = build()[name]
            for value, expected in ((2, first), (4, other_value), (4, same_again)):
                r = m.handle(request(value), neo)
                self.assertEqual((name, tuple(r["calls"].values()), r["items"]), (name, expected, neo("", {"x": value})))
            self.assertEqual(m.changed, 0)

    def test_store_that_is_off_behaves_like_s0(self):
        for name, m in build(Off).items():
            for value in (2, 2, 4):
                r = m.handle(request(value), neo)
                self.assertEqual((r["calls"]["query"], r["calls"]["normalize"] + r["calls"]["key"], r["items"]), (1, 1, neo("", {"x": value})), name)

    def test_new_day_empties_only_the_daily_stores(self):
        found = {}
        for name, m in build().items():
            m.handle(request(2), neo)
            m.new_day()
            found[name] = m.handle(request(2), neo)["calls"]["query"]
        self.assertEqual(found, {"S0": 1, "S1": 1, "S2": 0, "S3": 0, "S4": 0, "S5": 1, "S6": 0})

    def test_new_version_never_gets_an_old_entry(self):
        for versioned in (True, False):
            for name, m in build(versioned=versioned).items():
                m.handle(request(2), neo)
                m.schema = "v2"
                m.handle(request(2), neo)
                self.assertEqual(m.stale > 0, not versioned and name != "S0", name)       # without versions in the key it must be noticed

    def test_new_parts_data_drops_saved_results(self):
        m = build()["S5"]
        m.handle(request(2), neo)
        m.data = "d2"
        self.assertEqual((m.handle(request(2), neo)["from"], m.stale), ("key", 0))

    def test_failed_query_is_not_saved(self):
        m = build()["S6"]
        self.assertIsNone(m.handle(request(2), lambda q, p: None)["items"])
        self.assertEqual(m.handle(request(2), neo)["calls"]["query"], 1)

    def test_changed_content_is_noticed(self):
        m = build()["S6"]
        m.handle(request(2), neo)
        for k, v in m.by_text.d.items():
            m.by_text.d[k] = v.replace(">=", ">")
        m.handle(request(2), neo)
        self.assertEqual(m.changed, 1)


if __name__ == "__main__":
    unittest.main()
