"""Experiment 057: total cost, where a gain starts, and the smallest repeat share for Q and R. No LLM call.

  python -B cost.py > cost.json          # reads raw/main-*.jsonl, questions.json, repeat.json, stores.json
"""
from pathlib import Path
from statistics import mean, median
import json
import sys

import generate as G

HERE = Path(__file__).resolve().parent
# USD, ap-northeast-2, on demand, public AWS price files dated 2026-12-24 (ElastiCache) and 2026-12-18 (RDS), read 2026-12-29
HOURS, VALKEY, POSTGRES, DISK_GB = 730, 0.0192, 0.025, 0.131         # cache.t4g.micro, db.t4g.micro single AZ, gp3 per GB-month
NEW = {"none": 0, "valkey_daily": HOURS * VALKEY, "valkey_kept": HOURS * VALKEY, "postgres": HOURS * POSTGRES + 20 * DISK_GB}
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
    """Smallest repeat share, in steps of 0.1%p, at which the median or the p95 is at least 5% below saving nothing."""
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
    repeat, stores, questions = (json.loads((HERE / f).read_text(encoding="utf-8")) for f in ("repeat.json", "stores.json", "questions.json"))
    asking = questions["analysis_per_condition"]
    calls["analysis"] = {"usd": asking["usd_mean"], "median_s": median(r[0] for r in asking["records"]), "p95_s": quantile([r[0] for r in asking["records"]], .95)}
    analysis, norm, key, query = (calls[k]["usd"] for k in ("analysis", "normalize", "key", "query"))
    none = analysis + norm + query
    price = {"T": lambda hit: analysis + key + (1 - hit) * query, "QR": lambda hit: analysis + (1 - hit) * (norm + query)}      # USD per condition
    table = []
    for r in repeat["rows"]:
        n = r["per_day"] * MONTH
        row = {k: r[k] for k in ("per_day", "keys", "share", "gap")}
        row["none"] = n * none
        for what, hit in (("T", "T"), ("QR", "exact")):
            for where in ("valkey_daily", "valkey_kept", "postgres"):
                llm = n * price[what](r[f"{hit}_{'daily' if where == 'valkey_daily' else 'kept'}"]["mean"])
                row[f"{what}/{where}"] = {"store_exists": llm, "new_store": llm + NEW[where]}
        table.append(row)

    best_t = 1 - repeat["refused_share"]                                       # every key already saved
    save_t, save_qr = none - price["T"](best_t), lambda share: share * repeat["same_key"] * (norm + query)
    start = lambda where, saving: NEW[where] / MONTH / saving if saving > 0 else None
    starts = {"T, every key already saved": {w: start(w, save_t) for w in NEW if w != "none"},
              **{f"Q or R, {int(100 * h)}% repeated": {w: start(w, save_qr(h)) for w in NEW if w != "none"} for h in (0.10, 0.30)}}

    llm = []
    seconds = [r[0] for r in asking["records"]]
    conditions = sorted({t.split("/")[0] for t in rows})
    for i, c in enumerate(conditions):                                       # one recorded question analysis per condition, in turn
        for j in (1, 2, 3):
            if f"{c}/query{j}" in rows and f"{c}/normalize" in rows:
                a = seconds[(3 * i + j) % len(seconds)]
                llm.append((a, a + rows[f"{c}/normalize"]["seconds"] + rows[f"{c}/query{j}"]["seconds"]))
    shares = {}
    for name in ("Q/valkey_daily", "Q/valkey_kept", "Q/postgres", "R/valkey_daily", "R/valkey_kept", "R/postgres"):
        found, missed = (stores["replay"]["0.3"][name][k] for k in ("found", "not_found"))
        neo = missed["neo"]["median_ms"] / 1000
        base = [t + neo for _, t in llm]
        hit = [a + (found["store"]["median_ms"] + (found["neo"]["median_ms"] if name[0] == "Q" else 0)) / 1000 for a, _ in llm]
        t = smallest_share(base, [x + missed["store"]["median_ms"] / 1000 for x in base], hit)
        hits = min(x for x in t.values() if x is not None)
        shares[name] = {"time": t, "needed_hits": hits, "needed_repeats": hits / repeat["same_key"], "label": label(hits / repeat["same_key"])}
    return {"calls": calls, "usd_per_condition": {"none": none, "analysis": analysis, "normalize": norm, "normalize_with_key": key, "query": query, "T_all_saved": price["T"](best_t)},
            "new_store_month": NEW, "needed_per_day_new_store": starts, "smallest_share": shares, "table": table}


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    print(json.dumps(main(), ensure_ascii=False, indent=1))
