"""Experiment 052: allocating infrastructure cost to a request (LLM + infra) - which method is stable and explainable?

Synthetic daily request counts (Poisson on weekdays, 0 on weekends), seeded. LLM cost per request from the shared
042-044 model, fixed and variable infra from experiment 046. No AWS calls.
"""
from decimal import Decimal as D
from pathlib import Path
import json
import math
import random
import statistics
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "scenarios"))
from procurement_agent import BASE_TURNS, simulate  # noqa: E402

SEED = 52
MONTHS = 200                      # simulated 31-day periods per level
DAYS = 31                         # Monday start: 23 weekdays, 8 weekend days
WEEKDAYS = [d for d in range(DAYS) if d % 7 < 5]
LEVELS = (0, 5, 20, 100, 1000)    # mean successful-attempt requests per weekday
FAIL_RATE = 0.02                  # failed requests still pay full LLM + variable infra; excluded from the denominator
HOURS_MONTH = D(730)
DAYS_PER_730H = HOURS_MONTH / 24  # 30.4167
E046 = json.loads((HERE.parent / "046-eks-network-fixed-cost" / "result.json").read_text(encoding="utf-8"))


def base_inputs():
    """Baseline from 046 (config B, 1 AZ, On-Demand) and the 042-044 request model (tree, 50 rows, summary, 3 turns, Haiku 4.5)."""
    grid = {g["tier"]: g for g in E046["grid"] if g["config"] == "B" and g["az"] == 1 and not g["spot_mix"]}
    reqs = {t: D(v["requests_per_day"]) * 22 for t, v in E046["assumptions"]["tiers"].items()}
    var = {t: D(grid[t]["variable_usd"]) / reqs[t] for t in grid}
    return {"fixed_month_usd": D(grid["medium"]["fixed_usd"]), "variable_infra_per_request": var["medium"],
            "variable_infra_per_request_by_tier": var, "llm_per_request": simulate("tree", 50, "summary", turns=BASE_TURNS).total()}


def poisson(rng, lam):
    """Knuth's method on chunks of at most 30 so exp(-lam) does not underflow."""
    total, left = 0, lam
    while left > 0:
        step = min(left, 30)
        left -= step
        limit, k, p = math.exp(-step), 0, 1.0
        while True:
            p *= rng.random()
            if p <= limit:
                break
            k += 1
        total += k
    return total


def month(rng, level):
    attempts = [0] * DAYS
    for d in WEEKDAYS:
        attempts[d] = poisson(rng, level)
    success = [sum(1 for _ in range(a) if rng.random() >= FAIL_RATE) for a in attempts]
    return attempts, success


def allocate(inp, attempts, success):
    """Per-day method A, period method B and split method C for one 31-day period."""
    fixed_day = inp["fixed_month_usd"] / DAYS_PER_730H
    unit_var = inp["llm_per_request"] + inp["variable_infra_per_request"]
    a = [(fixed_day + unit_var * at) / s if s else None for at, s in zip(attempts, success)]
    total_attempts, total_success = sum(attempts), sum(success)
    fixed_period = fixed_day * DAYS
    b = (fixed_period + unit_var * total_attempts) / total_success if total_success else None
    c_var = unit_var * total_attempts / total_success if total_success else None
    c_fixed_share = fixed_period / total_success if total_success else None
    return {"A_daily": a, "B": b, "C_variable": c_var, "C_fixed_per_success": c_fixed_share, "fixed_period": fixed_period,
            "attempts": total_attempts, "success": total_success}


def stats(xs):
    xs = sorted(float(x) for x in xs if x is not None)
    if not xs:
        return {"n": 0}
    pct = lambda p: xs[min(len(xs) - 1, math.ceil(p * len(xs)) - 1)]
    mean = statistics.fmean(xs)
    return {"n": len(xs), "mean": round(mean, 4), "min": round(xs[0], 4), "max": round(xs[-1], 4), "p95": round(pct(0.95), 4),
            "p99": round(pct(0.99), 4), "cv": round(statistics.pstdev(xs) / mean, 4) if mean else None}


def run_level(inp, level, seed=SEED):
    rng = random.Random(f"{seed}-{level}")
    a_all, b_all, cv_all, cf_all, undefined_days, weekend_days, fail, att = [], [], [], [], 0, 0, 0, 0
    for _ in range(MONTHS):
        attempts, success = month(rng, level)
        r = allocate(inp, attempts, success)
        for d, v in enumerate(r["A_daily"]):
            if d in WEEKDAYS:
                a_all.append(v)
                undefined_days += v is None
            else:
                weekend_days += 1
        b_all.append(r["B"])
        cv_all.append(r["C_variable"])
        cf_all.append(r["C_fixed_per_success"])
        fail += r["attempts"] - r["success"]
        att += r["attempts"]
    return {"level": level, "A_weekday": stats(a_all), "A_weekday_undefined_days": undefined_days, "A_weekend_days_undefined": weekend_days,
            "B_monthly": stats(b_all), "B_undefined_months": sum(x is None for x in b_all),
            "C_variable_monthly": stats(cv_all), "C_fixed_per_success_monthly": stats(cf_all),
            "error_rate": round(fail / att, 4) if att else None}


def expected_curve(inp, levels):
    """Deterministic expected unit cost (method B) and fixed share per success."""
    fixed_period = inp["fixed_month_usd"] / DAYS_PER_730H * DAYS
    unit_var = inp["llm_per_request"] + inp["variable_infra_per_request"]
    out = []
    for lv in levels:
        succ = D(lv) * len(WEEKDAYS) * (1 - D(str(FAIL_RATE)))
        if not succ:
            out.append({"level": lv, "fixed_period_usd": str(fixed_period.quantize(D("0.01"))), "B_usd": None, "fixed_share": None})
            continue
        fixed_ps = fixed_period / succ
        var_ps = unit_var / (1 - D(str(FAIL_RATE)))
        out.append({"level": lv, "B_usd": str((fixed_ps + var_ps).quantize(D("0.0001"))), "fixed_per_success": str(fixed_ps.quantize(D("0.0001"))),
                    "variable_per_success": str(var_ps.quantize(D("0.0001"))), "fixed_share": str((fixed_ps / (fixed_ps + var_ps)).quantize(D("0.0001")))})
    return out


def break_even_level(inp):
    """Weekday requests at which the fixed share per success equals the LLM cost per success (method B)."""
    fixed_period = inp["fixed_month_usd"] / DAYS_PER_730H * DAYS
    llm_ps = inp["llm_per_request"] / (1 - D(str(FAIL_RATE)))
    return fixed_period / (llm_ps * len(WEEKDAYS) * (1 - D(str(FAIL_RATE))))


def sensitivity_20pct(inp, level):
    """Change in expected method-B unit cost when weekday requests drop or rise by 20 %."""
    base, lo, hi = (D(x["B_usd"]) for x in expected_curve(inp, (level, level * 0.8, level * 1.2)))
    return {"minus_20pct": str(((lo - base) / base).quantize(D("0.0001"))), "plus_20pct": str(((hi - base) / base).quantize(D("0.0001")))}


def real_reference():
    """Real-project reference (estimates): infra 236 USD per 31 days (optimized plan), LLM 0.34 - 0.71 USD per full flow."""
    per_730h = D(236) / DAYS * DAYS_PER_730H
    out = {}
    for llm in (D("0.34"), D("0.71")):
        inp = {"fixed_month_usd": per_730h, "variable_infra_per_request": base_inputs()["variable_infra_per_request"], "llm_per_request": llm}
        out[str(llm)] = {"curve": expected_curve(inp, LEVELS[1:]), "break_even_weekday_requests": str(break_even_level(inp).quantize(D("0.1"))),
                         "sensitivity_20pct_at_20": sensitivity_20pct(inp, 20)}
    return {"fixed_month_usd_730h": str(per_730h.quantize(D("0.01"))), "by_llm_cost": out}


def evaluate():
    inp = base_inputs()
    levels = [run_level(inp, lv) for lv in LEVELS]
    by = {r["level"]: r for r in levels}
    be = break_even_level(inp)
    return {
        "inputs": {"fixed_month_usd": str(inp["fixed_month_usd"]), "llm_per_request": str(inp["llm_per_request"]),
                   "variable_infra_per_request": str(inp["variable_infra_per_request"].quantize(D("0.000001"))),
                   "variable_infra_per_request_by_046_tier": {k: str(v.quantize(D("0.000001"))) for k, v in inp["variable_infra_per_request_by_tier"].items()},
                   "days": DAYS, "weekdays": len(WEEKDAYS), "months": MONTHS, "seed": SEED, "fail_rate": FAIL_RATE},
        "levels": levels,
        "expected_B": expected_curve(inp, LEVELS),
        "break_even_weekday_requests_fixed_equals_llm": str(be.quantize(D("0.1"))),
        "sensitivity_20pct": {str(lv): sensitivity_20pct(inp, lv) for lv in LEVELS[1:]},
        "real_reference": real_reference(),
        "hypotheses": {
            "H1_A_cv_at_least_25pct_up_to_20": {"result": all(by[lv]["A_weekday"]["cv"] >= 0.25 for lv in (5, 20)),
                                                "cv": {lv: by[lv]["A_weekday"]["cv"] for lv in (5, 20)}},
            "H2_B_fixed_below_llm_by_100": {"result": be <= 100, "break_even_weekday_requests": str(be.quantize(D("0.1")))},
            "H3_C_variable_cv_at_most_2pct_from_5": {"result": all(by[lv]["C_variable_monthly"]["cv"] <= 0.02 for lv in (5, 20, 100, 1000)),
                                                     "cv": {lv: by[lv]["C_variable_monthly"]["cv"] for lv in (5, 20, 100, 1000)}},
        },
    }


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    print(json.dumps(evaluate(), indent=1, ensure_ascii=False))
