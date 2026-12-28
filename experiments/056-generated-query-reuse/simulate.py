"""Experiment 056: LLM calls saved by reusing generated queries, daily-flushed cache vs. persistent table.

Standard library only. No AWS or LLM call. Reads inputs.json (numbers only) and measurement.json if present.

  py -3 -B simulate.py > result.json
"""
from collections import Counter
from concurrent.futures import ProcessPoolExecutor
from decimal import Decimal as D
from pathlib import Path
import itertools
import json
import os
import random
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "scenarios"))
from pricebook import emit  # noqa: E402
from procurement_agent import model_rates  # noqa: E402

INPUTS = json.loads((HERE / "inputs.json").read_text(encoding="utf-8"))
MODEL = "Claude Haiku 5.5"
OUTPUT_TOKENS = 250            # assumed output of one generation call
SEED, RUNS = 56, 500
HISTORY, TOP = 40, 20
METHODS = ("A", "B", "C1", "C2", "D")
PER_DAY, KINDS, DAYS, CHANGE_EVERY = (10, 20, 40), (1, 2, 4), (9, 22), (0, 5)
BASE = (20, 2, 9, 0)
# Post-hoc (added after the results were seen): what would make C2 as good as D? Not used for the hypotheses.
POSTHOC = {"prefill_20_of_40": (BASE, 40, 20), "prefill_50_of_40": (BASE, 40, 50), "prefill_100_of_40": (BASE, 40, 100), "prefill_all_of_40": (BASE, 40, None),
           "prefill_100_of_400": (BASE, 400, 100), "prefill_all_of_400": (BASE, 400, None),
           "schema_change_every_day": (BASE[:3] + (1,), 40, 20), "schema_change_every_2_days": (BASE[:3] + (2,), 40, 20)}
SIMILAR = 0.10                 # C2 and D within 10% count as similar (fixed before the run)


def name(cond):
    n, k, d, c = cond
    return f"per_day={n},kinds={k},days={d},schema_change={'every%dd' % c if c else 'none'}"


def key_table(questions, kinds):
    """All specs of one question share one condition kind. Key = (spec, kind)."""
    return [[[(s, kind) for s in specs] for kind in range(kinds)] for specs in questions]


def draw(rng, n, table):
    """n questions with replacement, each with an evenly drawn condition kind."""
    return [table[rng.randrange(len(table))][rng.randrange(len(table[0]))] for _ in range(n)]


def top_keys(history, top=TOP):
    """Most frequent keys; ties go to the key seen first (Counter keeps insertion order)."""
    return [k for k, _ in Counter(k for q in history for k in q).most_common(top)]


def replay(days, prefill, change_every=0):
    """Run every method over the same questions. `days` = list of days, each a list of questions (lists of keys).

    Returns per method: hits (lookups served from the store), live (keys generated while a user waits),
    morning (keys generated ahead of time). Generation calls = live + morning.
    A key is generated once and then served, so the live generations of a day are its distinct keys
    that are not in the store in the morning.
    """
    out = {m: {"hits": 0, "live": [], "morning": []} for m in METHODS}
    ready = set(prefill)
    table = set()                                # D
    for day, questions in enumerate(days):
        asked = [key for q in questions for key in q]
        distinct = set(asked)
        if day == 0 or (change_every and day % change_every == 0):
            table = set()                        # keys of the old schema version never match again
            out["C2"]["morning"] += prefill      # rebuild the saved file
        out["C1"]["morning"] += prefill
        live = {"A": asked, "B": distinct, "C1": distinct - ready, "C2": distinct - ready, "D": distinct - table}
        table |= distinct
        for m in METHODS:
            out[m]["live"] += live[m]
            out[m]["hits"] += len(asked) - len(live[m])
    return out


def percentile(values, p):
    v = sorted(values)
    return v[min(len(v) - 1, int(p * len(v)))]


def simulate(cond, runs=RUNS, inputs=INPUTS, history=HISTORY, top=TOP):
    n, kinds, ndays, change = cond
    tokens = [inputs["instruction_tokens"] + t for t in inputs["schema_tokens"]]
    table = key_table(inputs["questions"], kinds)
    rng = random.Random(f"{SEED}|{n}|{kinds}|{ndays}")    # same questions with and without schema change
    lookups = n * ndays * len(inputs["questions"][0])
    total = {m: {"hits": 0, "live": 0, "morning": 0, "input_tokens": 0} for m in METHODS}
    d_vs_b, c2_vs_d = [], []
    for _ in range(runs):
        prefill = top_keys(draw(rng, history, table), top)
        days = [draw(rng, n, table) for _ in range(ndays)]
        res = replay(days, prefill, change)
        gen = {}
        for m, r in res.items():
            t = total[m]
            t["hits"] += r["hits"]
            t["live"] += len(r["live"])
            t["morning"] += len(r["morning"])
            t["input_tokens"] += sum([tokens[s] for s, _ in r["live"]]) + sum([tokens[s] for s, _ in r["morning"]])
            gen[m] = len(r["live"]) + len(r["morning"])
        d_vs_b.append(gen["D"] / gen["B"])
        c2_vs_d.append(gen["C2"] / gen["D"])
    rate = model_rates()[MODEL]
    methods = {}
    for m, t in total.items():
        gen = t["live"] + t["morning"]
        usd = (D(t["input_tokens"]) * rate["in"] + D(gen * OUTPUT_TOKENS) * rate["out"]) / runs
        methods[m] = {"reuse_rate": round(t["hits"] / runs / lookups, 4),
                      "generation_calls": round(gen / runs, 2),
                      "generated_while_user_waits": round(t["live"] / runs, 2),
                      "generated_in_the_morning": round(t["morning"] / runs, 2),
                      "generation_cut_vs_A": round(1 - gen / runs / lookups, 4),
                      "all_llm_calls_cut_vs_A": round(1 - (lookups + gen / runs) / (2 * lookups), 4),
                      "generation_usd": str(usd.quantize(D("0.0001")))}
    g = {m: methods[m]["generation_calls"] for m in METHODS}
    return {"lookups": lookups, "methods": methods,
            "D_over_B": {"mean_ratio": round(g["D"] / g["B"], 4), "p05": round(percentile(d_vs_b, .05), 4), "p95": round(percentile(d_vs_b, .95), 4)},
            "C2_over_D": {"mean_ratio": round(g["C2"] / g["D"], 4), "p05": round(percentile(c2_vs_d, .05), 4), "p95": round(percentile(c2_vs_d, .95), 4)},
            "recommend": recommend(g["C2"], g["D"])}


def recommend(c2, d):
    """More than 10% fewer generation calls wins; otherwise similar."""
    if d < c2 * (1 - SIMILAR):
        return "D"
    if c2 < d * (1 - SIMILAR):
        return "C2"
    return "similar"


def storage(m, lookup_seconds):
    """Worst p95 per store and size, compared with the mean lookup time of the PoC."""
    out = {}
    for store, sizes in m["stores"].items():
        out[store] = {}
        for size, r in sizes["sizes"].items():
            worst = max(x["p95_ms"] for x in r["runs"])
            out[store][size] = {"p50_ms": [x["p50_ms"] for x in r["runs"]], "p95_ms": [x["p95_ms"] for x in r["runs"]], "p99_ms": [x["p99_ms"] for x in r["runs"]],
                                "worst_p95_share_of_poc_lookup": f"{worst / 1000 / lookup_seconds:.6f}",
                                "keys_before_restart": r["keys_before_restart"], "keys_after_restart": r["keys_after_restart"]}
    return out


def evaluate(runs=RUNS):
    conds = list(itertools.product(PER_DAY, KINDS, DAYS, CHANGE_EVERY))
    with ProcessPoolExecutor(max_workers=min(6, os.cpu_count() or 1)) as pool:    # each condition has its own seed
        res = dict(zip(map(name, conds), pool.map(simulate, conds, itertools.repeat(runs))))
        jobs = {k: pool.submit(simulate, c, runs, INPUTS, h, t) for k, (c, h, t) in POSTHOC.items()}
        posthoc = {}
        for k, job in jobs.items():
            x = job.result()
            posthoc[k] = {"generation_calls": {m: x["methods"][m]["generation_calls"] for m in METHODS}, "C2_generated_in_the_morning": x["methods"]["C2"]["generated_in_the_morning"],
                          "C2_over_D": x["C2_over_D"]["mean_ratio"], "D_over_B": x["D_over_B"]["mean_ratio"], "recommend": x["recommend"]}
    base, changed = res[name(BASE)], res[name(BASE[:3] + (5,))]
    rate = model_rates()[MODEL]
    hyp = {"H1_D_30pct_fewer_than_B": {"result": base["D_over_B"]["mean_ratio"] <= 0.70, "reduction": round(1 - base["D_over_B"]["mean_ratio"], 4)},
           "H2_C2_within_1_1x_of_D": {"result": base["C2_over_D"]["mean_ratio"] <= 1.10, "ratio": base["C2_over_D"]["mean_ratio"]},
           "H4_D_20pct_fewer_than_B_with_schema_change": {"result": changed["D_over_B"]["mean_ratio"] <= 0.80, "reduction": round(1 - changed["D_over_B"]["mean_ratio"], 4)}}
    out = {"config": {"model": MODEL, "output_tokens": OUTPUT_TOKENS, "seed": SEED, "runs": runs, "history_questions": HISTORY, "prefill_keys": TOP, "base": name(BASE),
                      "usd_per_1m_tokens": {k: str((rate[k] * 10 ** 6).normalize()) for k in ("in", "out")}, "instruction_tokens": INPUTS["instruction_tokens"],
                      "schema_tokens_mean": round(sum(INPUTS["schema_tokens"]) / len(INPUTS["schema_tokens"]), 1), "poc_mean_lookup_seconds": INPUTS["mean_lookup_seconds"]},
           "conditions": res, "recommend_count": dict(sorted(Counter(r["recommend"] for r in res.values()).items())), "hypotheses": hyp, "posthoc": posthoc}
    f = HERE / "measurement.json"
    if f.exists():
        m = json.loads(f.read_text(encoding="utf-8"))
        out["storage"] = storage(m, INPUTS["mean_lookup_seconds"])
        p95 = [x for s in out["storage"]["postgres"].values() for x in s["p95_ms"]]
        hyp["H3_postgres_p95_within_10ms"] = {"result": max(p95) <= 10, "worst_p95_ms": max(p95), "values": len(p95)}
    return out


if __name__ == "__main__":
    emit(evaluate())
