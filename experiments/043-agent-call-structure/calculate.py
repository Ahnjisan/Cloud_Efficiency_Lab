"""Experiment 043: single agent vs orchestrator tree, result hand-off mode, verification retries."""
from decimal import Decimal as D
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scenarios"))
from procurement_agent import A, LIGHT, PREFIX, TOP, emit, model_rates, monthly, simulate, vendor_tokens  # noqa: E402

ROWS = (10, 50, 200)
MODES = {"single": ("full", "result_id"), "tree": ("full", "summary", "result_id")}
FAIL = (D("0.05"), D("0.15"), D("0.30"))
MAX_RETRY = (1, 3)
Q = D("0.000001")


def row(structure, n, mode, cache=False, model=LIGHT, rates=None):
    s = simulate(structure, n, mode, cache=cache, pick=lambda a, k: model, rates=rates)
    by_agent = {}
    for c in s.calls:
        by_agent[c["agent"]] = by_agent.get(c["agent"], 0) + 1
    return {"structure": structure, "rows": n, "mode": mode, "cache": cache, "model": model, "calls": len(s.calls),
            "calls_by_agent": by_agent, "input_tokens": s.tokens("input"), "output_tokens": s.tokens("output"),
            "cache_read": s.tokens("cache_read"), "cache_write": s.tokens("cache_write"),
            "max_call_input": max(c["input"] for c in s.calls), "bytes": s.bytes(),
            "usd_per_request": str(s.total().quantize(Q)), "monthly_usd": monthly(s.total())}


def retry_costs(structure, n, mode, rates):
    """Cost of the request with 0..3 retries; element j is the extra cost of retry j."""
    totals = [simulate(structure, n, mode, retries=j, rates=rates).total() for j in range(4)]
    return totals[0], [totals[j] - totals[j - 1] for j in range(1, 4)]


def expected(base, extra, p, max_retry):
    return base + sum((p ** j) * extra[j - 1] for j in range(1, max_retry + 1))


def evaluate():
    rates = model_rates()
    grid = [row(st, n, mode, cache, model, rates) for st in MODES for n in ROWS for mode in MODES[st]
            for cache in (False, True) for model in (LIGHT, TOP)]
    pick = lambda **kw: next(g for g in grid if all(g[a] == b for a, b in kw.items()))
    base = dict(cache=False, model=LIGHT)
    single = pick(structure="single", rows=50, mode="full", **base)
    for g in grid:
        ref = pick(structure="single", rows=g["rows"], mode="full", cache=g["cache"], model=g["model"])
        g["calls_vs_single_full"] = round(g["calls"] / ref["calls"], 3)
        g["input_vs_single_full"] = round(g["input_tokens"] / ref["input_tokens"], 3)
        g["usd_vs_single_full"] = round(float(D(g["usd_per_request"]) / D(ref["usd_per_request"])), 3)
    tree = pick(structure="tree", rows=50, mode="full", **base)
    h2 = {}
    for st in MODES:
        full = D(pick(structure=st, rows=200, mode="full", **base)["usd_per_request"])
        rid = D(pick(structure=st, rows=200, mode="result_id", **base)["usd_per_request"])
        h2[st] = {"full_usd": str(full), "result_id_usd": str(rid), "saving": round(float(1 - rid / full), 4)}
    retries = []
    for st, mode in (("tree", "summary"), ("tree", "full"), ("single", "full")):
        b, extra = retry_costs(st, 50, mode, rates)
        for p in FAIL:
            for mr in MAX_RETRY:
                e = expected(b, extra, p, mr)
                retries.append({"structure": st, "mode": mode, "rows": 50, "fail_rate": str(p), "max_retry": mr, "base_usd": str(b.quantize(Q)),
                                "retry_usd": [str(x.quantize(Q)) for x in extra], "expected_usd": str(e.quantize(Q)),
                                "increase_over_base": round(float(e / b - 1), 4), "escalation_rate": str((p ** (mr + 1)).quantize(Q)),
                                "monthly_usd": monthly(e)})
    rp = lambda mr: next(D(r["expected_usd"]) for r in retries if r["structure"] == "tree" and r["mode"] == "summary"
                         and r["fail_rate"] == "0.15" and r["max_retry"] == mr)
    return {
        "assumptions": {"tokens": A, "prefix_tokens": PREFIX, "vendor_list_tokens": {str(n): vendor_tokens(n) for n in ROWS},
                        "models": {m: {k: str(v) for k, v in r.items()} for m, r in rates.items() if m in (LIGHT, TOP)}},
        "grid": grid, "retries": retries,
        "hypotheses": {
            "H1_tree_calls_ge_2x_and_costlier": {"result": tree["calls"] >= 2 * single["calls"] and D(tree["usd_per_request"]) > D(single["usd_per_request"]),
                                                 "single_calls": single["calls"], "tree_calls": tree["calls"],
                                                 "single_usd": single["usd_per_request"], "tree_usd": tree["usd_per_request"]},
            "H2_result_id_saves_ge_50pct_at_200": {"result": all(v["saving"] >= 0.5 for v in h2.values()), **h2},
            "H3_max3_ge_5pct_over_max1_at_15pct": {"result": rp(3) >= rp(1) * D("1.05"), "max1_usd": str(rp(1)), "max3_usd": str(rp(3)),
                                                   "ratio": round(float(rp(3) / rp(1)), 4)},
        },
    }


if __name__ == "__main__":
    emit(evaluate())
