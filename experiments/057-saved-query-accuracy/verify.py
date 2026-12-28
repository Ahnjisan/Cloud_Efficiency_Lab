"""Experiment 057: compute the main numbers a second time, without score.py, reuse.py, repeat.py or cost.py. No LLM call.

  python -B verify.py <bolt url of the corrected graph>

Queries are run again on Neo4j. New values are put in by a different rule than reuse.py: parameter / old value gives the scale,
and the same scale times the new value gives the new parameter. Exits with 1 when a number differs.
"""
from collections import defaultdict
from math import isclose
from pathlib import Path
from statistics import mean
import json
import random
import re
import sys

HERE = Path(__file__).resolve().parent
read = lambda name: json.loads((HERE / name).read_text(encoding="utf-8"))
UNIT = {"p": 1e-12, "n": 1e-9, "u": 1e-6, "μ": 1e-6, "µ": 1e-6, "m": 1e-3, "k": 1e3, "K": 1e3, "M": 1e6, "G": 1e9}
bad = []


def check(name, mine, published, tolerance=1e-9):
    ok = isclose(mine, published, rel_tol=tolerance, abs_tol=tolerance)
    print("ok  " if ok else "DIFF", name, mine, published)
    if not ok:
        bad.append(name)


def rows(stage):
    return {r["tag"]: r for f in (HERE / "raw").glob(f"{stage}-*.jsonl") for r in map(json.loads, f.read_text(encoding="utf-8").splitlines())}


def body(text):
    found = re.search(r"\{.*\}", text, re.S)
    try:
        return json.loads(found.group(0)) if found else None
    except ValueError:
        return None


def size(text):
    """A written value in base units: '400kHz' -> 400000."""
    m = re.match(r"\s*([-+]?[\d,]*\.?\d+)\s*([a-zA-Zμµ]?)([a-zA-ZΩ]?)", text)
    return float(m.group(1).replace(",", "")) * (UNIT.get(m.group(2), 1) if m.group(3) or m.group(2) in "kKMG" and m.group(2) else 1)


class Graph:
    def __init__(self, url):
        import neo4j
        self.neo4j, self.driver, self.seen = neo4j, neo4j.GraphDatabase.driver(url, notifications_min_severity="OFF"), {}

    def __call__(self, query, params):
        query = re.sub(r"\bLIMIT\s+(\d+|\$\w+)", "LIMIT 100000", query, flags=re.I)
        key = json.dumps([query, params], sort_keys=True)
        if key not in self.seen:
            try:
                with self.driver.session(default_access_mode="READ") as s:
                    ids = [r.get("item_id") for r in s.run(query, params)]
                self.seen[key] = None if None in ids else set(ids)
            except self.neo4j.exceptions.Neo4jError:
                self.seen[key] = None
        return self.seen[key]


def move(value, old, new):
    """The parameter for the new condition, or None when the old values do not explain it in exactly one way."""
    options = set()
    for i, o in enumerate(old):
        if o and value:
            scale = value / o
            power = [e for e in range(-15, 16, 3) if isclose(scale, 10.0 ** e, rel_tol=1e-9)]
            if power:
                options.add(float(f"{new[i] * 10.0 ** power[0]:.12g}"))
        elif o == value == 0:
            options.add(new[i])
    return options.pop() if len(options) == 1 else None


def one(v, old, new):
    """Numbers and numbers written as text are moved; other text stays, unless it has a digit (then: None)."""
    if type(v) in (int, float):
        return move(v, old, new)
    if isinstance(v, str) and re.search(r"\d", v):
        try:
            moved = move(float(v), old, new)
        except ValueError:
            return None
        return None if moved is None else str(int(moved) if moved == int(moved) else moved)
    return v


def accuracy(graph):
    sample, load, main = read("sample.json"), read("load_check.json")["specs"], rows("main")
    published = read("score_fixed.json")["all"]
    good, made, pairs, skipped, seen_pairs = {}, {}, defaultdict(lambda: defaultdict(list)), 0, 0
    use = [(s, c) for s in sample["specs"] if load[s["spec_id"]]["ok"] for c in s["conditions"]]
    for s, c in use:
        for i in (1, 2, 3):
            q = body(main[f"{c['id']}/query{i}"]["text"])
            query, params = (q or {}).get("query") or (q or {}).get("cypher"), (q or {}).get("parameters") or (q or {}).get("params") or {}
            got = graph(query, params) if query else None
            good[c["id"], i], made[c["id"], i] = got == set(c["answer"]), (query, params, got is not None)
    check("A exact", mean(good.values()), published["A"]["exact"])
    check("A queries", len(good), published["A"]["queries"])
    rate = {c["id"]: mean(good[c["id"], i] for i in (1, 2, 3)) for _, c in use}
    group = defaultdict(list)
    for s, c in use:
        k = (body(main[f"{c['id']}/key"]["text"]) or {}).get("reuse_key") or {}
        group[s["spec_id"], k.get("target"), k.get("operator"), k.get("value_count")].append(c)
    for (spec, *_), cs in group.items():
        for giver in cs:
            for i in (1, 2, 3):
                query, params, ran = made[giver["id"], i]
                for taker in cs:
                    if taker is giver or not ran:
                        continue
                    seen_pairs += 1
                    old, new = ([size(v) for v in c["values"]] for c in (giver, taker))
                    swapped = {}
                    for name, v in params.items():
                        if name.lower() not in ("limit", "spec_id", "source", "spec_name"):
                            v = [one(x, old, new) for x in v] if isinstance(v, list) else one(v, old, new)
                        swapped[name] = v
                    if any(v is None or isinstance(v, list) and None in v for k, v in swapped.items() if params[k] is not None):
                        skipped += 1
                        continue
                    pairs[spec][taker["id"]].append(graph(query, swapped) == set(taker["answer"]))
    check("K2b pairs", seen_pairs, published["K2b"]["pairs"])
    per = {s: mean(mean(v) - rate[t] for t, v in ts.items()) for s, ts in pairs.items()}
    print("     refused by the second rule", skipped, "published", published["K2b"]["pairs"] - published["K2b"]["reused"])
    check("K2b specs", len(per), published["K2b"]["specs"])
    check("K2b difference (second rule)", mean(per.values()), published["K2b"]["difference"])
    theirs = published["K2b"]["per_spec"]
    check("K2b specs with the same difference", sum(isclose(per[x], theirs[x], abs_tol=1e-9) for x in theirs), len(theirs))
    check("K2b difference from per-spec values", mean(theirs.values()), published["K2b"]["difference"])
    rng, v = random.Random(1), list(theirs.values())
    draws = sorted(mean(rng.choices(v, k=len(v))) for _ in range(10000))
    check("K2b low (other seed)", draws[250], published["K2b"]["low"], 5e-4)
    check("K2b high (other seed)", draws[9749], published["K2b"]["high"], 5e-4)


def money():
    main, cost, rep, ask = rows("main"), read("cost.json"), read("repeat.json"), rows("questions")
    usd = lambda r: ((r["usage"]["input_tokens"] + r["usage"]["cache_creation_input_tokens"] + r["usage"]["cache_read_input_tokens"]) * 0.10 + r["usage"]["output_tokens"] * 0.50) / 1e6
    part = {k: mean(usd(r) for t, r in main.items() if re.search(p, t)) for k, p in (("normalize", "/normalize$"), ("normalize_with_key", "/key$"), ("query", r"/query\d$"))}
    for k, v in part.items():
        check(f"USD {k}", v, cost["usd_per_condition"][k])
    analysis = cost["usd_per_condition"]["analysis"]
    none = analysis + part["normalize"] + part["query"]
    check("USD none", none, cost["usd_per_condition"]["none"])
    for r, t in zip(rep["rows"], cost["table"]):
        n = 30 * r["per_day"]
        for where, kind, fee in (("valkey_daily", "daily", 14.016), ("valkey_kept", "kept", 14.016), ("postgres", "kept", 20.87)):
            for name, llm in (("T", analysis + part["normalize_with_key"] + (1 - r[f"T_{kind}"]["mean"]) * part["query"]),
                              ("QR", analysis + (1 - r[f"exact_{kind}"]["mean"]) * (part["normalize"] + part["query"]))):
                if not (isclose(n * llm, t[f"{name}/{where}"]["store_exists"], rel_tol=1e-9) and isclose(n * llm + fee, t[f"{name}/{where}"]["new_store"], rel_tol=1e-9)):
                    bad.append(f"table {r['per_day']}/{r['keys']}/{r['share']}/{r['gap']} {name}/{where}")
    print("ok  " if not any(b.startswith("table") for b in bad) else "DIFF", "cost table cells", 6 * len(cost["table"]))
    check("questions: calls", len(ask), read("questions.json")["calls"])


def reuse_rate():
    """T kept: a key is new with chance (1 - 1/K)^n. Checked where no request repeats."""
    rep = read("repeat.json")
    for r in rep["rows"]:
        if r["share"] == 0 and r["gap"] == 0:
            kinds, first = 108 * r["keys"], 90 * r["per_day"]
            n = 30 * r["per_day"]
            expected = (1 - rep["refused_share"]) * (1 - mean((1 - 1 / kinds) ** (first + i) for i in range(n)))
            check(f"T kept {r['per_day']}/day {r['keys']} keys (formula)", expected, r["T_kept"]["mean"], 0.01)


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    accuracy(Graph(sys.argv[1]))
    money()
    reuse_rate()
    print("differences:", bad)
    sys.exit(bool(bad))
