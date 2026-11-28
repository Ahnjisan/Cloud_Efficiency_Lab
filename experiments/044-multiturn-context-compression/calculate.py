"""Experiment 044: input-token growth over turns and what summarisation / tool-result clearing / caching do to it."""
from decimal import Decimal as D
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scenarios"))
from procurement_agent import A, BASE_TURNS, LIGHT, TOP, emit, model_rates, monthly, simulate  # noqa: E402

MAX_TURNS = 10
POLICIES = ("none", "summarize", "clear", "both")
CACHES = ("off", "auto", "auto_cold")
MODES = ("summary", "full")
Q = D("0.000001")
ORCH = lambda c: c["agent"] == "orchestrator"


def run(policy, cache, mode, model, rates):
    s = simulate("tree", 50, mode, turns=MAX_TURNS, cache=cache != "off", cold_turns=cache == "auto_cold", policy=policy,
                 pick=lambda a, k: model, rates=rates)
    turns, cum_orch, cum_all = [], D(0), D(0)
    for t in range(1, MAX_TURNS + 1):
        calls = [c for c in s.calls if c["turn"] == t]
        orch = [c for c in calls if ORCH(c)]
        main = [c for c in orch if c["kind"] != "summary"]
        summ = [c for c in orch if c["kind"] == "summary"]
        cum_orch += sum((c["usd"] for c in orch), D(0))
        cum_all += sum((c["usd"] for c in calls), D(0))
        turns.append({"turn": t, "orch_calls": len(main), "summary_calls": len(summ),
                      "orch_input": sum(c["input"] for c in main), "avg_call_input": round(sum(c["input"] for c in main) / len(main)),
                      "summary_input": sum(c["input"] for c in summ), "cache_read": sum(c["cache_read"] for c in main),
                      "cache_write": sum(c["cache_write"] for c in main),
                      "orch_usd": str(sum((c["usd"] for c in orch), D(0)).quantize(Q)), "summary_usd": str(sum((c["usd"] for c in summ), D(0)).quantize(Q)),
                      "cum_orch_usd": str(cum_orch.quantize(Q)), "cum_all_usd": str(cum_all.quantize(Q))})
    for t in turns:
        t["avg_input_vs_turn1"] = round(t["avg_call_input"] / turns[0]["avg_call_input"], 2)
    return {"policy": policy, "cache": cache, "mode": mode, "model": model, "turns": turns,
            "monthly_usd_all_at_base_turns": monthly(turns[BASE_TURNS - 1]["cum_all_usd"])}


def first_turn_cheaper(a, b, key="cum_orch_usd"):
    """First turn at which cumulative cost of `a` is below `b`; None if never within MAX_TURNS."""
    return next((x["turn"] for x, y in zip(a["turns"], b["turns"]) if D(x[key]) < D(y[key])), None)


def evaluate():
    rates = model_rates()
    runs = [run(p, c, m, model, rates) for model in (LIGHT, TOP) for m in MODES for c in CACHES for p in POLICIES]
    get = lambda **kw: next(r for r in runs if all(r[a] == b for a, b in kw.items()))
    breakeven = []
    for model in (LIGHT, TOP):
        for m in MODES:
            for c in CACHES:
                none = get(policy="none", cache=c, mode=m, model=model)
                for p in POLICIES[1:]:
                    r = get(policy=p, cache=c, mode=m, model=model)
                    breakeven.append({"model": model, "mode": m, "cache": c, "policy": p, "first_turn_cheaper_than_none": first_turn_cheaper(r, none),
                                      "cum_usd_turn10": r["turns"][-1]["cum_orch_usd"], "none_cum_usd_turn10": none["turns"][-1]["cum_orch_usd"],
                                      "ratio_turn10": round(float(D(r["turns"][-1]["cum_orch_usd"]) / D(none["turns"][-1]["cum_orch_usd"])), 3)})
    base = get(policy="none", cache="off", mode="summary", model=LIGHT)
    summ = get(policy="summarize", cache="off", mode="summary", model=LIGHT)
    h1 = D(base["turns"][-1]["cum_orch_usd"]) / D(base["turns"][0]["cum_orch_usd"])
    h2_turn = first_turn_cheaper(summ, base)
    c_none = get(policy="none", cache="auto", mode="summary", model=LIGHT)
    c_summ = get(policy="summarize", cache="auto", mode="summary", model=LIGHT)
    h3 = all(D(x["cum_orch_usd"]) >= D(y["cum_orch_usd"]) for x, y in zip(c_summ["turns"], c_none["turns"])) and \
        D(c_summ["turns"][-1]["cum_orch_usd"]) > D(c_none["turns"][-1]["cum_orch_usd"])
    return {
        "assumptions": {k: A[k] for k in ("user", "delegate", "final_orch", "final_analysis", "final_search", "final_quote", "sum_trigger", "sum_keep",
                                          "sum_trim", "sum_prompt", "sum_out", "clear_trigger", "clear_keep", "clear_placeholder")},
        "runs": runs, "breakeven": breakeven,
        "hypotheses": {
            "H1_10_turns_ge_20x_turn1": {"result": h1 >= 20, "ratio": round(float(h1), 2)},
            "H2_summarize_cheaper_within_5_turns": {"result": h2_turn is not None and h2_turn <= 5, "first_turn_cheaper": h2_turn},
            "H3_cache_plus_summarize_costlier_than_cache_only": {"result": h3, "cache_only_turn10": c_none["turns"][-1]["cum_orch_usd"],
                                                                 "cache_plus_summarize_turn10": c_summ["turns"][-1]["cum_orch_usd"]},
        },
    }


if __name__ == "__main__":
    emit(evaluate())
