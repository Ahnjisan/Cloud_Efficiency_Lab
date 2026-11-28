"""Experiment 042: all-top model vs light model with fallback/routing vs rule preprocessing (cost only, quality not tested)."""
from decimal import Decimal as D
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scenarios"))
from procurement_agent import LIGHT, TOP, TURNS, emit, model_rates, monthly, simulate  # noqa: E402

FALLBACK = (D("0"), D("0.10"), D("0.30"), D("0.50"))
RULE = (D("0"), D("0.20"), D("0.40"))
PAIRS = {"4.x": (LIGHT, TOP), "5.5": ("Claude Haiku 5.5", "Claude Sonnet 5.5")}
Q = D("0.000001")


def cost(turns, model, rule, rates):
    return simulate("tree", 50, "summary", turns=turns, rule=rule, pick=lambda a, k: model, rates=rates).total()


def synth_only(turns, light, top, rule, rates):
    """Top model only for the orchestrator's final synthesis call of each turn."""
    return simulate("tree", 50, "summary", turns=turns, rule=rule, rates=rates,
                    pick=lambda a, k: top if (a == "orchestrator" and k == "final") else light).total()


def mix(c, r):
    """Expected cost when share r of requests is handled by the rule path. c = (no-rule cost, rule cost)."""
    return (1 - r) * c[0] + r * c[1]


def evaluate():
    rates = model_rates()
    out = {"configs": [], "breakeven": [], "calls": {}}
    for pair, (light, top) in PAIRS.items():
        for turns in TURNS:
            cl = tuple(cost(turns, light, rule, rates) for rule in (False, True))
            ct = tuple(cost(turns, top, rule, rates) for rule in (False, True))
            cs = tuple(synth_only(turns, light, top, rule, rates) for rule in (False, True))
            all_top = mix(ct, D(0))
            rows = [("all_top", None, D(0), all_top), ("all_light", None, D(0), mix(cl, D(0)))]
            for r in RULE:
                for f in FALLBACK:
                    rows.append(("light_fallback", f, r, mix(cl, r) + f * mix(ct, r)))
                    rows.append(("light_route", f, r, (1 - f) * mix(cl, r) + f * mix(ct, r)))
                rows.append(("synthesis_top_only", None, r, mix(cs, r)))
            for name, f, r, usd in rows:
                out["configs"].append({"pair": pair, "turns": turns, "config": name, "fallback": None if f is None else str(f), "rule_share": str(r),
                                       "usd_per_request": str(usd.quantize(Q)), "vs_all_top": round(float(usd / all_top), 4), "monthly_usd": monthly(usd)})
            out["breakeven"].append({"pair": pair, "turns": turns, "light_usd": str(cl[0].quantize(Q)), "top_usd": str(ct[0].quantize(Q)),
                                     "fallback_breakeven": round(float(1 - cl[0] / ct[0]), 4),
                                     "rule_path_saving_per_request": round(float(1 - cl[1] / cl[0]), 4)})
    s = simulate("tree", 50, "summary", turns=3, rates=rates)
    sr = simulate("tree", 50, "summary", turns=3, rule=True, rates=rates)
    out["calls"] = {"no_rule": len(s.calls), "rule": len(sr.calls), "input_no_rule": s.tokens("input"), "input_rule": sr.tokens("input")}
    get = lambda **kw: D(next(c for c in out["configs"] if all(c[a] == b for a, b in kw.items()))["usd_per_request"])
    base = dict(pair="4.x", turns=3)
    top = get(config="all_top", **base)
    fb50 = get(config="light_fallback", fallback="0.50", rule_share="0", **base)
    fb10 = get(config="light_fallback", fallback="0.10", rule_share="0", **base)
    fb10r40 = get(config="light_fallback", fallback="0.10", rule_share="0.40", **base)
    syn = get(config="synthesis_top_only", rule_share="0", **base)
    out["hypotheses"] = {
        "H1_fallback_50pct_cheaper_than_all_top": {"result": fb50 < top, "fallback_50_usd": str(fb50), "all_top_usd": str(top)},
        "H2_rule_40pct_saves_ge_10pct": {"result": 1 - fb10r40 / fb10 >= D("0.10"), "saving": round(float(1 - fb10r40 / fb10), 4),
                                         "without_rule_usd": str(fb10), "with_rule_usd": str(fb10r40)},
        "H3_synthesis_top_only_cheaper_than_fallback_10pct": {"result": syn < fb10, "synthesis_top_only_usd": str(syn), "fallback_10_usd": str(fb10)},
    }
    return out


if __name__ == "__main__":
    emit(evaluate())
