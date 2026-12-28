"""Experiment 056, post-hoc: how reuse changes with the number of specs and the skew of demand.

Added after the results were seen; it does not change any hypothesis or verdict. Every distribution here is an
ASSUMPTION: a question asks for 5 different specs, spec popularity follows Zipf(s). The PoC data is not used.
Other settings are the base condition (20 questions a day, 2 condition kinds, 9 days, no schema change).

  py -3 -B posthoc_scale.py > result_posthoc_scale.json
"""
from collections import Counter
from concurrent.futures import ProcessPoolExecutor
from itertools import accumulate
import itertools
import math
import os
import random

from simulate import BASE, HISTORY, RUNS, SEED, TOP, emit, recommend, replay, top_keys

SPECS = (100, 500, 2_000, 10_000)
SKEW = {"uniform": 0.0, "weak": 0.7, "strong": 1.0}
SPECS_PER_QUESTION = 5
VALUE_BYTES = 1024                  # assumed size of one saved query, as in measure.py (no row or index overhead)
# Boundary, fixed before running: reuse is "not worth it" when under 10% of lookups are reused,
# i.e. under 5% of all LLM calls are saved (normalization is never saved).
MIN_REUSE = 0.10
MAX_SPECS = 10 ** 8                 # upper end of the boundary search
METHODS = ("B", "C2", "D")


def draw(rng, n, cum, kinds):
    """n questions: 5 different specs by popularity, one condition kind per question."""
    out, population = [], range(len(cum))
    for _ in range(n):
        specs = []
        while len(specs) < SPECS_PER_QUESTION:
            s = rng.choices(population, cum_weights=cum)[0]
            if s not in specs:
                specs.append(s)
        kind = rng.randrange(kinds)
        out.append([(s, kind) for s in specs])
    return out


def stored(days, prefill):
    """Entries written to each store and entries never read back. B and C2 count one entry per key and day."""
    per_day = [Counter(k for q in day for k in q) for day in days]
    ready = set(prefill)
    b = [(len(c), sum(v == 1 for v in c.values())) for c in per_day]
    c2 = [(len(ready | set(c)), sum(k not in c for k in ready) + sum(v == 1 for k, v in c.items() if k not in ready)) for c in per_day]
    whole = sum(per_day, Counter())
    return {"B": (sum(x for x, _ in b), sum(y for _, y in b), max(x for x, _ in b)),
            "C2": (sum(x for x, _ in c2), sum(y for _, y in c2), max(x for x, _ in c2)),
            "D": (len(whole), sum(v == 1 for v in whole.values()), len(whole))}


def simulate_scale(specs, s, runs=RUNS):
    per_day, kinds, ndays, _ = BASE
    cum = list(accumulate((i + 1) ** -s for i in range(specs)))
    rng = random.Random(f"{SEED}|scale|{specs}|{s}")
    lookups = per_day * ndays * SPECS_PER_QUESTION
    hits, gen, entries, unused, peak = (Counter() for _ in range(5))
    for _ in range(runs):
        prefill = top_keys(draw(rng, HISTORY, cum, kinds), TOP)
        days = [draw(rng, per_day, cum, kinds) for _ in range(ndays)]
        r, st = replay(days, prefill), stored(days, prefill)
        for m in METHODS:
            hits[m] += r[m]["hits"]
            gen[m] += len(r[m]["live"]) + len(r[m]["morning"])
            entries[m] += st[m][0]
            unused[m] += st[m][1]
            peak[m] += st[m][2]
    out = {m: {"reuse_rate": round(hits[m] / runs / lookups, 4), "generation_calls": round(gen[m] / runs, 2),
               "all_llm_calls_cut_vs_A": round((lookups - gen[m] / runs) / (2 * lookups), 4),
               "never_reused_share_of_saved": round(unused[m] / entries[m], 4),
               "saved_queries_at_peak": round(peak[m] / runs, 1), "saved_kb_at_peak": round(peak[m] / runs * VALUE_BYTES / 1024, 1)} for m in METHODS}
    return {"methods": out, "C2_over_D": round(gen["C2"] / gen["D"], 4), "D_over_B": round(gen["D"] / gen["B"], 4),
            "recommend": recommend(gen["C2"], gen["D"]), "D_worth_it": out["D"]["reuse_rate"] >= MIN_REUSE,
            "formula_reuse_D": round(expected_reuse(specs, s, lookups, kinds), 4)}


def ranks(specs):
    """(rank, how many specs it stands for): exact up to 2,000, then bins 1% wide."""
    exact = min(specs, 2000)
    out, low = [(i, 1) for i in range(1, exact + 1)], exact + 1
    while low <= specs:
        high = min(specs, low + max(1, low // 100) - 1)
        out.append((math.sqrt(low * high), high - low + 1))
        low = high + 1
    return out


def expected_reuse(specs, s, lookups, kinds):
    """Expected share of lookups whose key was seen before, for independent lookups (close to the simulation)."""
    r = ranks(specs)
    total = sum(n * i ** -s for i, n in r)
    distinct = sum(n * kinds * -math.expm1(lookups * math.log1p(-(i ** -s) / total / kinds)) for i, n in r)
    return 1 - distinct / lookups


def largest_specs(s, lookups, kinds):
    """Most specs with which at least MIN_REUSE of the lookups are reused; None if still true at MAX_SPECS."""
    if expected_reuse(MAX_SPECS, s, lookups, kinds) >= MIN_REUSE:
        return None
    low, high = 2, MAX_SPECS
    while high - low > 1:
        mid = (low + high) // 2
        low, high = (mid, high) if expected_reuse(mid, s, lookups, kinds) >= MIN_REUSE else (low, mid)
    return low


def days_needed(specs, s, per_day_lookups, kinds):
    d = 1
    while expected_reuse(specs, s, per_day_lookups * d, kinds) < MIN_REUSE:
        d += 1
    return d


def evaluate(runs=RUNS):
    per_day, kinds, ndays, _ = BASE
    daily = per_day * SPECS_PER_QUESTION
    grid = list(itertools.product(SPECS, SKEW))
    with ProcessPoolExecutor(max_workers=min(6, os.cpu_count() or 1)) as pool:
        res = pool.map(simulate_scale, [n for n, _ in grid], [SKEW[k] for _, k in grid], itertools.repeat(runs))
        conditions = {f"specs={n},skew={k}": r for (n, k), r in zip(grid, res)}
    boundary = {k: {"most_specs_D_9_days": largest_specs(s, daily * ndays, kinds), "most_specs_B_1_day": largest_specs(s, daily, kinds),
                    "days_until_D_reaches_10pct": {str(n): days_needed(n, s, daily, kinds) for n in SPECS}} for k, s in SKEW.items()}
    return {"note": "post-hoc; all distributions are assumptions", "config": {"specs": SPECS, "zipf_s": SKEW, "specs_per_question": SPECS_PER_QUESTION, "questions_per_day": per_day,
            "kinds": kinds, "days": ndays, "runs": runs, "seed": SEED, "saved_query_bytes": VALUE_BYTES, "min_reuse": MIN_REUSE, "max_specs_searched": MAX_SPECS},
            "conditions": conditions, "boundary": boundary}


if __name__ == "__main__":
    emit(evaluate())
