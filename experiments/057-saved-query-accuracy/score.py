"""Experiment 057, stage 1: score the saved answers. No LLM call.

  python -B score.py <folder that holds Rec> <graph name> <bolt url> [out.json]

Query results are kept in raw/exec-<graph name>.json, so a second run needs no Neo4j either.
"""
from collections import Counter, defaultdict
from pathlib import Path
from statistics import mean
import hashlib
import json
import random
import sys

import generate as G
import reuse

HERE = Path(__file__).resolve().parent
BIG, SEED, DRAWS, MARGIN, MIN_SPECS = 100000, 57, 10000, -0.05, 25


class Database:
    """Runs a query once and remembers the item ids, or the error."""

    def __init__(self, name, url):
        self.file, self.url, self.driver = HERE / "raw" / f"exec-{name}.json", url, None
        self.seen = json.loads(self.file.read_text(encoding="utf-8")) if self.file.exists() else {}

    def __call__(self, query, params):
        key = hashlib.sha256(json.dumps([query, params], ensure_ascii=False, sort_keys=True).encode()).hexdigest()
        if key not in self.seen:
            self.seen[key] = self.ask(query, params)
        return self.seen[key]

    def ask(self, query, params):
        import neo4j
        self.driver = self.driver or neo4j.GraphDatabase.driver(self.url, notifications_min_severity="OFF")
        try:
            with self.driver.session(default_access_mode="READ") as s:
                rows = s.run(neo4j.Query(query, timeout=20), params).data()
        except (neo4j.exceptions.ClientError, neo4j.exceptions.DatabaseError, neo4j.exceptions.TransientError) as e:
            return {"error": e.code}
        if any(row.get("item_id") is None for row in rows):
            return {"error": "no item_id"}
        return {"items": sorted({row["item_id"] for row in rows})}

    def save(self):
        self.file.write_text(json.dumps(self.seen, ensure_ascii=False), encoding="utf-8", newline="\n")


def big_limit(query):
    return reuse.LIMIT.sub(f"LIMIT {BIG}", query)


def llm_key(answer):
    """(target, operator, value count) from the LLM, or None when it is missing or not one of the allowed words."""
    k = answer.get("reuse_key") if isinstance(answer, dict) else None
    if not isinstance(k, dict) or k.get("target") not in G.TARGETS or k.get("operator") not in G.OPERATORS or type(k.get("value_count")) is not int:
        return None
    return k["target"], k["operator"], k["value_count"]


def gold_key(c):
    return G.GOLD_TARGET[c["target"]], c["kind"], len(c["values"])


def judge(run, query, params, answer, limit=big_limit):
    got = run(limit(query), params)
    if "error" in got:
        return {"ok": False, "error": got["error"], "precision": None, "recall": 0.0}
    hit = len(set(got["items"]) & set(answer))
    return {"ok": got["items"] == sorted(answer), "error": None, "precision": hit / len(got["items"]) if got["items"] else None, "recall": hit / len(answer)}


def fresh(run, conditions):
    """A. conditions: [{spec, c, normal, key, queries}] -> adds the judged generations."""
    for x in conditions:
        x["a"] = [judge(run, *q, x["c"]["answer"]) if q else {"ok": False, "error": e, "precision": None, "recall": 0.0} for q, e in x["queries"]]
        x["a_rate"] = mean(j["ok"] for j in x["a"])
    return conditions


KEYS = {"K1a": lambda x: gold_key(x["c"])[1], "K2a": lambda x: gold_key(x["c"]),
        "K1b": lambda x: x["key"] and x["key"][1], "K2b": lambda x: x["key"]}


def reused(run, conditions, key):
    """B. Every saved query is offered to every other condition of the same spec and key."""
    pairs = []
    groups = defaultdict(list)
    for x in conditions:
        if key(x) is not None:
            groups[x["spec"]["spec_id"], key(x)].append(x)
    for group in groups.values():
        for giver in group:
            for (q, _), own in zip(giver["queries"], giver["a"]):
                if q is None or own["error"]:                      # never saved
                    continue
                for taker in group:
                    if taker is giver or taker["normal"] is None:
                        continue
                    pair = {"spec": giver["spec"]["spec_id"], "type": giver["spec"].get("type"), "kind": taker["c"]["kind"], "giver": giver["c"]["id"],
                            "taker": taker["c"]["id"], "giver_ok": own["ok"], "a_rate": taker["a_rate"], "same_gold": gold_key(giver["c"]) == gold_key(taker["c"])}
                    try:
                        old, new = (reuse.quantities(y["normal"], y["spec"]["spec_name"], y["c"]["context"]) for y in (giver, taker))
                        params = reuse.substitute(*q, old, new)
                    except reuse.NotReusable as e:
                        pairs.append({**pair, "refused": str(e)})
                        continue
                    pairs.append({**pair, "refused": None, **judge(run, q[0], params, taker["c"]["answer"])})
    return pairs


def difference(pairs):
    """Per spec: mean over its receiving conditions of (B rate - A rate). Then a bootstrap over whole specs."""
    by = defaultdict(lambda: defaultdict(list))
    for p in pairs:
        if not p["refused"]:
            by[p["spec"]][p["taker"]].append(p)
    per_spec = {s: mean(mean(p["ok"] for p in ps) - ps[0]["a_rate"] for ps in takers.values()) for s, takers in by.items()}
    if not per_spec:
        return {"specs": 0}
    values, rng = [per_spec[s] for s in sorted(per_spec)], random.Random(SEED)
    draws = sorted(mean(rng.choices(values, k=len(values))) for _ in range(DRAWS))
    level = lambda f: mean(mean(f(ps) for ps in takers.values()) for takers in by.values())
    return {"specs": len(values), "difference": mean(values), "low": draws[int(0.025 * DRAWS)], "high": draws[int(0.975 * DRAWS) - 1],
            "a": level(lambda ps: ps[0]["a_rate"]), "b": level(lambda ps: mean(p["ok"] for p in ps)), "per_spec": per_spec}


def verdict(d):
    if d["specs"] < MIN_SPECS:
        return "판단 보류(스펙 부족)"
    return "통과" if d["low"] > MARGIN else "실패" if d["high"] < MARGIN else "판단 보류"


def summary(pairs):
    used = [p for p in pairs if not p["refused"]]
    precision = [p["precision"] for p in used if p["precision"] is not None]
    d = difference(pairs)
    return {**d, "verdict": verdict(d), "pairs": len(pairs), "reused": len(used), "refused": dict(Counter(p["refused"] for p in pairs if p["refused"])),
            "refused_share": 1 - len(used) / len(pairs) if pairs else None, "exact": mean(p["ok"] for p in used) if used else None,
            "precision": mean(precision) if precision else None, "recall": mean(p["recall"] for p in used) if used else None,
            "errors": sum(bool(p["error"]) for p in used), "wrong_after_wrong": sum(not p["ok"] and not p["giver_ok"] for p in used),
            "wrong_after_right": sum(not p["ok"] and p["giver_ok"] for p in used), "right_after_wrong": sum(p["ok"] and not p["giver_ok"] for p in used),
            "wrong_key_pairs": sum(not p["same_gold"] for p in used)}


def fresh_summary(conditions):
    a = [j for x in conditions for j in x["a"]]
    if not a:
        return None
    by = defaultdict(list)
    for x in conditions:
        by[x["spec"]["spec_id"]].append(x["a_rate"])
    precision = [j["precision"] for j in a if j["precision"] is not None]
    return {"specs": len(by), "queries": len(a), "exact": mean(j["ok"] for j in a), "exact_by_spec": mean(map(mean, by.values())),
            "precision": mean(precision) if precision else None, "recall": mean(j["recall"] for j in a), "errors": dict(Counter(j["error"] for j in a if j["error"]))}


def collect(folder, stage="main"):
    agent, schemas = G.poc(folder)
    saved, out = G.saved_rows(stage), []
    for spec, c in G.work_list(stage):
        normal, keyed, queries = G.run_condition(agent, schemas[spec["spec_id"]], spec, c, None, saved)
        out.append({"spec": spec, "c": c, "normal": normal[0] and normal[0]["normalized_condition"], "normal_error": normal[1],
                    "key": llm_key(keyed[0]), "key_error": keyed[1], "queries": queries})
    return out


def table(run, conditions):
    fresh(run, conditions)
    pairs = {name: reused(run, conditions, key) for name, key in KEYS.items()}
    part = lambda f: {"A": fresh_summary([x for x in conditions if f(x["spec"]["spec_id"], x["spec"].get("type"), x["c"]["kind"])]),
                      **{n: summary([p for p in ps if f(p["spec"], p["type"], p["kind"])]) for n, ps in pairs.items()}}
    wrong_key = [x for x in conditions if x["key"] != gold_key(x["c"])]
    limited = [(x, judge(run, *q, x["c"]["answer"], limit=lambda t: t)["ok"], j["ok"]) for x in conditions for (q, _), j in zip(x["queries"], x["a"]) if q]
    return {"all": part(lambda s, t, k: True), "without_psrr": part(lambda s, t, k: s != "DigiKey_2064"),
            "by_type": {t: part(lambda s, u, k, t=t: u == t) for t in sorted({x["spec"].get("type") for x in conditions})},
            "by_kind": {t: part(lambda s, u, k, t=t: k == t) for t in sorted({x["c"]["kind"] for x in conditions})},
            "normalization_errors": sum(x["normal"] is None for x in conditions), "conditions": len(conditions),
            "key_missing": sum(x["key"] is None for x in conditions), "key_wrong": len(wrong_key),
            "key_wrong_parts": dict(Counter(n for x in wrong_key if x["key"] for n, g, k in zip(("target", "operator", "value_count"), gold_key(x["c"]), x["key"]) if g != k)),
            "limit_100_breaks": sum(b and not a for _, a, b in limited), "limit_100_breaks_specs": sorted({x["spec"]["spec_id"] for x, a, b in limited if b and not a})}


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    db = Database(sys.argv[2], sys.argv[3])
    result = table(db, collect(sys.argv[1]))
    db.save()
    text = json.dumps(result, ensure_ascii=False, indent=1)
    if sys.argv[4:]:
        Path(sys.argv[4]).write_text(text + "\n", encoding="utf-8", newline="\n")
    for name, r in result["all"].items():
        print(name, {k: v for k, v in r.items() if k != "per_spec"})
