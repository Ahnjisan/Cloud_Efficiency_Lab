"""Experiment 051: Spot discount (public data, not measured) and the real-project test-node cost; summarises measurement.json.

Price: spot-public-2026-12-07.json (public Spot price snapshot + Spot Instance Advisor). On-Demand: AWS Price List EC2 offer
(InfraFit snapshot ec2-ebs-ondemand-apn2-2026-11-11). No AWS calls.
"""
from decimal import Decimal as D
from itertools import combinations
from pathlib import Path
import json
import statistics
import sys

HERE = Path(__file__).resolve().parent
PUB = json.loads((HERE / "spot-public-2026-12-07.json").read_text(encoding="utf-8"))
ON_DEMAND = {"t3.medium": D("0.052"), "t3a.medium": D("0.0468"), "t4g.medium": D("0.0416")}   # USD/hour, offer published 2026-11-10
ARCH = {"t3.medium": "x86_64", "t3a.medium": "x86_64", "t4g.medium": "arm64"}
ASSUMED_046 = (D("0.60"), D("0.40"), D("0.70"))
TARGET = D("0.60")
# Real project (generic): 2 x t3.medium, integration test 16 weekdays x 10 h on Spot, demo week 8 days x 24 h On-Demand.
NODES, TEST_DAYS, TEST_HOURS, DEMO_DAYS, DEMO_HOURS = 2, 16, 10, 8, 24
BASE_TYPE = "t3.medium"
RANGE_UPPER = {r["index"]: D(r["max"]) / 100 for r in PUB["interruption_ranges"]}   # upper bound of interruption share per month
RERUN_HOURS = D(1)   # assumed lost test time per interruption (rerun), both nodes On-Demand-priced


def prices():
    out = {}
    for t, v in PUB["types"].items():
        spot = D(v["spot_usd_hour"])
        out[t] = {"on_demand": ON_DEMAND[t], "spot_now": spot, "arch": ARCH[t],
                  "discount_now_vs_own_od": 1 - spot / ON_DEMAND[t], "discount_now_vs_t3_od": 1 - spot / ON_DEMAND[BASE_TYPE],
                  "advisor_savings": D(v["advisor_savings_pct"]) / 100, "advisor_interruption_range": v["advisor_interruption_range"],
                  "interruption_upper_per_month": RANGE_UPPER[v["advisor_interruption_range"]]}
    return out


def cheapest_combos(p):
    rows = []
    for n in (1, 2, 3):
        for combo in combinations(p, n):
            best = min(combo, key=lambda t: p[t]["spot_now"])
            rows.append({"types": list(combo), "multi_arch": len({ARCH[t] for t in combo}) > 1, "cheapest_now": best,
                         "spot_now": str(p[best]["spot_now"]), "discount_vs_t3_od": str(p[best]["discount_now_vs_t3_od"].quantize(D("0.0001"))),
                         "worst_interruption_range": max(p[t]["advisor_interruption_range"] for t in combo)})
    return rows


def project_cost(discount=None, spot_price=None, interruption_upper=D(0)):
    """Monthly cost of the generic real-project schedule. Either a discount on t3.medium On-Demand or a direct Spot price."""
    od = ON_DEMAND[BASE_TYPE]
    test_hours = D(NODES * TEST_DAYS * TEST_HOURS)
    demo = NODES * DEMO_DAYS * DEMO_HOURS * od
    test_od = test_hours * od
    test_spot = test_hours * (spot_price if spot_price is not None else od * (1 - discount))
    interruptions = test_hours / 730 * interruption_upper           # expected reclaims at the advisor's upper bound
    rerun = interruptions * RERUN_HOURS * NODES * od
    return {"all_on_demand": test_od + demo, "with_spot": test_spot + demo + rerun, "saving": test_od - test_spot - rerun,
            "test_on_demand": test_od, "test_spot": test_spot, "demo_on_demand": demo, "expected_interruptions": interruptions, "rerun_usd": rerun}


def q(x, places="0.01"):
    return str(D(x).quantize(D(places)))


def costs(p):
    out = {}
    for d in ASSUMED_046:
        out[f"assumed_{d}"] = project_cost(discount=d)
    t3 = p[BASE_TYPE]
    out["advisor_t3"] = project_cost(discount=t3["advisor_savings"], interruption_upper=t3["interruption_upper_per_month"])
    for t in p:
        out[f"spot_now_{t}"] = project_cost(spot_price=p[t]["spot_now"], interruption_upper=p[t]["interruption_upper_per_month"])
    return {k: {kk: q(v, "0.0001") if kk == "expected_interruptions" else q(v) for kk, v in c.items()} for k, c in out.items()}


def simulation_summary():
    path = HERE / "measurement.json"
    if not path.exists():
        return {"status": "not_run"}
    m = json.loads(path.read_text(encoding="utf-8"))
    out = {"status": "run", "env": m.get("env"), "reps": m["reps"], "modes": {}}
    for mode in m["modes"]:
        rs = [r for r in m["results"] if r["mode"] == mode and "error" not in r]
        errs = [r for r in m["results"] if r["mode"] == mode and "error" in r]
        if not rs:
            out["modes"][mode] = {"ok_reps": 0, "errors": len(errs)}
            continue
        ck = [r["jobs"][f"ckpt-{mode}-{r['rep']}"] for r in rs]
        nk = [r["jobs"][f"nockpt-{mode}-{r['rep']}"] for r in rs]
        relocate = [r["web_two_ready_after_s"] for r in rs if r["web_two_ready_after_s"] is not None]
        out["modes"][mode] = {
            "ok_reps": len(rs), "errors": len(errs),
            "web_two_ready_after_s": relocate, "web_two_ready_median_s": statistics.median(relocate) if relocate else None,
            "web_never_back": sum(r["web_two_ready_after_s"] is None for r in rs),
            "probe_failures": [r["probe_failures"] for r in rs], "probes": [r["probes"] for r in rs],
            "failure_window_s": [r["failure_window_s"] for r in rs],
            "last_failure_after_s": [round(r["first_failure_after_s"] + r["failure_window_s"] - 0.2, 2) if r["probe_failures"] else None for r in rs],
            "failure_share": [round(r["probe_failures"] / r["probes"], 4) for r in rs],
            "ckpt_start_steps": [j.get("start_step") for j in ck], "ckpt_lost_steps": [j.get("lost_steps") for j in ck],
            "ckpt_restart_after_s": [j.get("restart_after_s") for j in ck],
            "nockpt_start_steps": [j.get("start_step") for j in nk], "nockpt_lost_steps": [j.get("lost_steps") for j in nk],
            "nockpt_restart_after_s": [j.get("restart_after_s") for j in nk],
            "jobs_started_on_worker": all(j.get("node_before") == "spot051-m02" for j in ck + nk),
        }
    return out


def evaluate():
    p = prices()
    sim = simulation_summary()
    t3 = p[BASE_TYPE]
    hyp = {"H1_advisor_t3_discount_at_least_60pct": {"result": t3["advisor_savings"] >= TARGET, "advisor_savings": str(t3["advisor_savings"]),
                                                    "spot_now_discount": q(t3["discount_now_vs_own_od"], "0.0001")}}
    if sim["status"] == "run":
        dr, ab = sim["modes"].get("drain"), sim["modes"].get("abrupt")
        hyp["H2_drain_zero_failures_abrupt_window_le_30s"] = {
            "result": (bool(dr and dr["ok_reps"] and all(f == 0 for f in dr["probe_failures"]))
                       and bool(ab and ab["ok_reps"] and all(w <= 30 for w in ab["failure_window_s"]))),
            "drain_failures": dr and dr["probe_failures"], "abrupt_window_s": ab and ab["failure_window_s"]}
        cks = [(s, l) for mm in sim["modes"].values() if mm.get("ok_reps") for s, l in zip(mm["ckpt_start_steps"], mm["ckpt_lost_steps"])]
        nks = [s for mm in sim["modes"].values() if mm.get("ok_reps") for s in mm["nockpt_start_steps"]]
        hyp["H3_checkpoint_resumes"] = {"result": bool(cks) and all(s is not None and s > 0 and l is not None and l <= 10 for s, l in cks)
                                        and all(s == 0 for s in nks), "ckpt_start_lost": cks, "nockpt_starts": nks}
    else:
        hyp["H2_drain_zero_failures_abrupt_window_le_30s"] = {"result": None, "reason": "simulation not run"}
        hyp["H3_checkpoint_resumes"] = {"result": None, "reason": "simulation not run"}
    return {
        "source": {"spot": PUB["spot_price_source"], "advisor": PUB["advisor_source"], "retrieved_at": PUB["retrieved_at"],
                   "on_demand": "AWS Price List EC2 offer ap-northeast-2, published 2026-11-10 (InfraFit snapshot ec2-ebs-ondemand-apn2-2026-11-11)",
                   "measured_history": "not run: ec2:DescribeSpotPriceHistory denied for the read-only profile"},
        "prices": {t: {k: (q(v, "0.0001") if isinstance(v, D) else v) for k, v in x.items()} for t, x in p.items()},
        "cheapest_combinations": cheapest_combos(p),
        "project": {"nodes": NODES, "test_node_hours": NODES * TEST_DAYS * TEST_HOURS, "demo_node_hours": NODES * DEMO_DAYS * DEMO_HOURS,
                    "on_demand_usd_hour": str(ON_DEMAND[BASE_TYPE]), "rerun_hours_per_interruption": str(RERUN_HOURS), "costs": costs(p)},
        "simulation": sim,
        "hypotheses": hyp,
    }


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    print(json.dumps(evaluate(), indent=1, ensure_ascii=False))
