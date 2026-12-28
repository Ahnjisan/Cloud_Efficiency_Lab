"""Experiment 057, stage 2: how often something saved is found, for assumed requests. No LLM, no database. About a minute.

  python -B repeat.py <T: share of found queries that cannot be reused> <Q, R: chance that a repeated condition gets the same key> > repeat.json

The two arguments are measured (stage 1 and questions.py). Everything else is an assumption: there is no log of real requests.
Specs (108) and keys are drawn uniformly. The stores fill for 90 days, then 30 days are counted.
"""
from concurrent.futures import ProcessPoolExecutor
from itertools import product
from statistics import mean
import json
import random
import sys

SPECS, SEEDS, FILL, DAYS = 108, 20, 90, 30
PER_DAY, KEYS, SHARES, GAPS = (10, 100, 1000), (1, 4, 16), (0, 0.10, 0.30), (0, 7, 30, 90)
NAMES = ("T_daily", "T_kept", "exact_daily", "exact_kept", "T_kept_first_30_days")


def stream(per_day, keys, share, gap, refused, same, seed):
    """Share of the counted requests that find something usable. exact = Q and R, which use the same key."""
    rng = random.Random(f"{per_day}/{keys}/{share}/{gap}/{seed}")
    history, new, kept_text, kept_key, hits = [], 0, set(), set(), [0] * 5
    for day in range(FILL + DAYS):
        today_text, today_key, asked = set(), set(), []
        history.append(asked)
        for _ in range(per_day):
            earlier = history[day - gap] if day >= gap else []
            repeat = rng.random() < share
            if repeat and earlier:
                text, key = rng.choice(earlier)
                if rng.random() >= same:                             # the LLM wrote the same condition differently
                    new += 1
                    text = new
            else:
                new += 1
                text, key = new, rng.randrange(SPECS * keys)
            usable = rng.random() >= refused
            if day >= FILL:
                hits[0] += key in today_key and usable
                hits[1] += key in kept_key and usable
                hits[2] += text in today_text
                hits[3] += text in kept_text
            elif day < 30:
                hits[4] += key in kept_key and usable
            asked.append((text, key))
            today_text.add(text)
            today_key.add(key)
            kept_text.add(text)
            kept_key.add(key)
    return [h / (30 * per_day) for h in hits]


def cell(args):
    rows = zip(*(stream(*args, seed) for seed in range(SEEDS)))
    return {n: {"mean": mean(r), "min": min(r), "max": max(r)} for n, r in zip(NAMES, rows)}


def main(refused, same):
    grid = list(product(PER_DAY, KEYS, SHARES, GAPS))
    with ProcessPoolExecutor(8) as pool:
        rows = list(pool.map(cell, [(*g, refused, same) for g in sorted(grid, reverse=True)]))
    found = dict(zip(sorted(grid, reverse=True), rows))
    return {"refused_share": refused, "same_key": same, "specs": SPECS, "fill_days": FILL, "days": DAYS, "seeds": SEEDS,
            "rows": [{**dict(zip(("per_day", "keys", "share", "gap"), g)), **found[g]} for g in grid]}


if __name__ == "__main__":
    print(json.dumps(main(float(sys.argv[1]), float(sys.argv[2])), indent=1))
