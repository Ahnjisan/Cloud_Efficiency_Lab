"""Experiment 057, stage 2: how often a saved query is found, for assumed request counts and key counts. No LLM, no database.

  python -B repeat.py <share of found queries that cannot be reused, from stage 1> > repeat.json

Every input is an assumption; there is no log of real requests. Specs (108) and keys are drawn uniformly.
"""
from concurrent.futures import ProcessPoolExecutor
from itertools import product
from statistics import mean
import json
import random
import sys

SPECS, SEEDS, DAYS = 108, 20, 30
PER_DAY, KEYS = (10, 50, 100, 300, 1000), (1, 2, 4, 8, 16)
SHARES, GAPS, REWORDED = (0, 0.05, 0.10, 0.30, 0.50), (0, 7, 30, 90), (0, 0.20, 0.50)
FIXED = {"per_day": 100, "keys": 4}                  # for the second table; the first 90 days only fill the stores


def by_key(per_day, keys, refused, seed):
    """Share of requests answered with a saved query: store emptied every day, store kept."""
    rng, kept, hits_daily, hits_kept = random.Random(f"{per_day}/{keys}/{seed}"), set(), 0, 0
    for _ in range(DAYS):
        today = set()
        for _ in range(per_day):
            k, usable = rng.randrange(SPECS * keys), rng.random() >= refused
            hits_daily += k in today and usable
            hits_kept += k in kept and usable
            today.add(k)
            kept.add(k)
    return hits_daily / (DAYS * per_day), hits_kept / (DAYS * per_day)


def exact(share, gap, reworded, refused, seed):
    """Requests that repeat an earlier condition after `gap` days. -> (S1 by key within the day, S5 results within the day, S6 kept)."""
    rng, history, new, kept, hits = random.Random(f"{share}/{gap}/{reworded}/{seed}"), [], 0, set(), [0, 0, 0]
    for day in range(90 + DAYS):
        today, today_keys, asked = set(), set(), []
        history.append(asked)
        for _ in range(FIXED["per_day"]):
            earlier = history[day - gap] if day >= gap else []
            if rng.random() < share and earlier:
                text, key = rng.choice(earlier)
                if rng.random() < reworded:                        # the same condition in other words is a new text
                    new += 1
                    text = new
            else:
                new += 1
                text, key = new, rng.randrange(SPECS * FIXED["keys"])
            usable = rng.random() >= refused
            if day >= 90:
                hits[0] += key in today_keys and usable
                hits[1] += text in today
                hits[2] += text in kept
            asked.append((text, key))
            today.add(text)
            today_keys.add(key)
            kept.add(text)
    return tuple(h / (DAYS * FIXED["per_day"]) for h in hits)


def spread(values):
    return {"mean": mean(values), "min": min(values), "max": max(values)}


def cell(job):
    kind, args = job
    rows = list(zip(*(globals()[kind](*args, seed) for seed in range(SEEDS))))
    return [spread(r) for r in rows]


def main(refused):
    a, b = list(product(PER_DAY, KEYS)), list(product(SHARES, GAPS, REWORDED))
    with ProcessPoolExecutor(6) as pool:
        first = list(pool.map(cell, [("by_key", (*x, refused)) for x in a]))
        second = list(pool.map(cell, [("exact", (*x, refused)) for x in b]))
    return {"refused_share": refused, "specs": SPECS, "days": DAYS, "seeds": SEEDS, "fixed": FIXED,
            "by_key": [{"per_day": n, "keys": k, "daily": r[0], "kept": r[1]} for (n, k), r in zip(a, first)],
            "exact": [{"share": p, "gap": g, "reworded": w, "S1": r[0], "S5": r[1], "S6": r[2]} for (p, g, w), r in zip(b, second)]}


if __name__ == "__main__":
    print(json.dumps(main(float(sys.argv[1])), indent=1))
