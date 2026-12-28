"""Experiment 057: total cost, where a gain starts, and the smallest repeat share for S5 and S6. No LLM call.

  python -B cost.py > cost.json          # reads raw/main-*.jsonl, score_fixed.json, repeat.json, stores.json
"""
from pathlib import Path
from statistics import mean, median
import json
import sys

import generate as G

HERE = Path(__file__).resolve().parent
# USD, ap-northeast-2, on demand, public AWS price files dated 2026-12-24 (ElastiCache) and 2026-12-18 (RDS), read 2026-12-29
HOURS, VALKEY, POSTGRES, DISK_GB = 730, 0.0192, 0.025, 0.131         # cache.t4g.micro, db.t4g.micro single AZ, gp3 per GB-month
NEW = {"S0": 0, "S1": HOURS * VALKEY, "S2": HOURS * VALKEY, "S3": HOURS * POSTGRES + 20 * DISK_GB, "S4": HOURS * (VALKEY + POSTGRES) + 20 * DISK_GB,
       "S5": HOURS * VALKEY, "S6": HOURS * POSTGRES + 20 * DISK_GB}
MONTH = 30


def plain(usage):
    """The same tokens without any cache marker, which is how the PoC calls the model."""
    p = G.llm.PRICE
    return (sum(v for k, v in usage.items() if k != "output_tokens") * p["input_tokens"] + usage["output_tokens"] * p["output_tokens"]) / 1e6


def quantile(values, q):
    v = sorted(values)
    return v[min(len(v) - 1, int(q * len(v)))]


def mixed_quantile(miss, hit, share, q):
    """Quantile when a share of the requests takes a time from `hit` and the rest one from `miss`."""
    rows = sorted([(t, (1 - share) / len(miss)) for t in miss] + [(t, share / len(hit)) for t in hit])
    total = 0
    for t, w in rows:
        total += w
        if total >= q - 1e-12:
            return t
    return rows[-1][0]


def smallest_share(base, miss, hit):
    """Smallest repeat share, in steps of 0.1%p, at which the median or the p95 is at least 5% below S0."""
    want = {q: 0.95 * mixed_quantile(base, base, 0, q) for q in (0.5, 0.95)}
    first = {q: next((s / 1000 for s in range(1001) if mixed_quantile(miss, hit, s / 1000, q) <= want[q]), None) for q in want}
    return {"median": first[0.5], "p95": first[0.95]}


def label(share):
    return "도입하지 않음" if share is None or share > 0.30 else "도입 후보" if share <= 0.10 else "판단 보류"


def main():
    rows = G.saved_rows("main")
    kinds = {"normalize": lambda t: t.endswith("/normalize"), "key": lambda t: t.endswith("/key"), "query": lambda t: "/query" in t}
    calls = {}
    for name, f in kinds.items():
        r = [v for k, v in rows.items() if f(k)]
        tokens = {k: mean(x["usage"][k] for x in r) for k in r[0]["usage"]}
        calls[name] = {"calls": len(r), "tokens": tokens, "usd": mean(plain(x["usage"]) for x in r), "usd_cached": mean(x["usd"] for x in r),
                       "median_s": median(x["seconds"] for x in r), "p95_s": quantile([x["seconds"] for x in r], .95)}
    norm, key, query = (calls[k]["usd"] for k in ("normalize", "key", "query"))
    repeat, stores = (json.loads((HERE / f).read_text(encoding="utf-8")) for f in ("repeat.json", "stores.json"))
    s0 = norm + query
    by_key = []
    for r in repeat["by_key"]:
        n = r["per_day"] * MONTH
        month = {"S0": n * s0, **{s: n * (key + (1 - r[kept]["mean"]) * query) for s, kept in (("S1", "daily"), ("S2", "kept"), ("S3", "kept"), ("S4", "kept"))}}
        by_key.append({"per_day": r["per_day"], "keys": r["keys"], "llm_month": month, "with_new_store": {s: v + NEW[s] for s, v in month.items()}})
    n = repeat["fixed"]["per_day"] * MONTH
    exact = [{**{k: r[k] for k in ("share", "gap", "reworded")}, "llm_month": {"S0": n * s0, "S1": n * (key + (1 - r["S1"]["mean"]) * query),
              "S5": n * ((1 - r["S5"]["mean"]) * key + (1 - max(r["S1"]["mean"], r["S5"]["mean"])) * query),
              "S5_results_only": n * (1 - r["S5"]["mean"]) * s0, "S6": n * (1 - r["S6"]["mean"]) * s0}} for r in repeat["exact"]]

    best = 1 - repeat["refused_share"]                                    # every key already saved
    saving = {"S1-S4, every key already saved": s0 - key - (1 - best) * query, "S6, per repeated request": s0}
    starts = {s: (NEW[s] / MONTH / saving["S1-S4, every key already saved"] if saving["S1-S4, every key already saved"] > 0 else None) for s in ("S1", "S2", "S3", "S4")}
    starts_s6 = {str(h): NEW["S6"] / MONTH / (h * s0) for h in (0.05, 0.10, 0.30, 0.50)}
    starts_s5 = {str(h): NEW["S5"] / MONTH / (h * s0) for h in (0.05, 0.10, 0.30, 0.50)}

    llm = [rows[f"{c}/normalize"]["seconds"] + rows[f"{c}/query{i}"]["seconds"] for c in sorted({t.split("/")[0] for t in rows}) for i in (1, 2, 3)
           if f"{c}/query{i}" in rows and f"{c}/normalize" in rows]
    replay = stores["replay"]["0.1"]
    neo, store = (replay["S6"]["found"][k]["median_ms"] / 1000 for k in ("neo", "store"))
    miss_store = replay["S6"]["not_found"]["store"]["median_ms"] / 1000
    base = [t + neo for t in llm]
    shares = {"S6": smallest_share(base, [t + miss_store for t in base], [store + neo]), "S5_results_only": smallest_share(base, [t + miss_store for t in base], [store])}
    final = {s: {"time": v, "cost_existing_store": 0.0, "needed": min(x for x in v.values() if x is not None), "label": label(min(x for x in v.values() if x is not None))} for s, v in shares.items()}
    return {"calls": calls, "usd_per_request": {"S0": s0, "normalize": norm, "normalize_with_key": key, "query": query}, "new_store_month": NEW, "saving": saving,
            "needed_per_day_new_store": {**starts, "S6_by_repeat_share": starts_s6, "S5_by_repeat_share": starts_s5}, "smallest_share": final, "by_key": by_key, "exact": exact}


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    print(json.dumps(main(), ensure_ascii=False, indent=1))
