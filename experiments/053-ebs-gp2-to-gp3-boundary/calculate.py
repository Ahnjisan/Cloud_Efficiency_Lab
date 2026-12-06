"""Experiment 053: where does a gp2 -> gp3 conversion stop saving money or lose performance? (Seoul, calculation only, no AWS calls)."""
from decimal import Decimal as D, ROUND_CEILING
from pathlib import Path
import json
import sys

HERE = Path(__file__).resolve().parent
RATES = json.loads((HERE / "rates.json").read_text(encoding="utf-8"))
R = {k: D(RATES[k]) for k in ("gp2_gib_month", "gp3_gib_month", "gp3_iops_month_over_3000", "gp3_mibps_month_over_125")}
SIZES = (8, 20, 100, 500, 1000, 2000, 5000)
GP3_FREE_IOPS, GP3_FREE_MIBPS = 3000, 125
GP3_MAX_IOPS_PER_GIB, GP3_MIBPS_PER_IOPS = 500, D("0.25")
HEADROOM = D("1.2")          # observed peak x 1.2, capped at what gp2 can deliver (like-for-like, not an upgrade)
SAVING_TARGET = D("0.10")    # H2: at least 10 % cheaper after buying matching performance


def gp2_performance(size):
    """gp2 per AWS docs: 3 IOPS/GiB (100..16,000), burst 3,000 below 1,000 GiB; 128 MiB/s <=170 GiB, 250 MiB/s above (171-333 GiB is burst)."""
    baseline = min(max(3 * size, 100), 16000)
    peak = max(baseline, 3000) if size < 1000 else baseline
    mibps = 128 if size <= 170 else 250
    return {"baseline_iops": baseline, "peak_iops": peak, "peak_mibps": mibps, "throughput_is_burst": 170 < size < 334}


def gp2_cost(size):
    return R["gp2_gib_month"] * size


def gp3_cost(size, iops=GP3_FREE_IOPS, mibps=GP3_FREE_MIBPS):
    """Same formula as InfraFit cost/ec2_ebs.py ebs_monthly(volume_type='gp3')."""
    return (R["gp3_gib_month"] * size + R["gp3_iops_month_over_3000"] * max(0, iops - GP3_FREE_IOPS)
            + R["gp3_mibps_month_over_125"] * max(0, mibps - GP3_FREE_MIBPS))


def gp3_feasible(size, iops, mibps):
    return iops <= GP3_MAX_IOPS_PER_GIB * size and D(mibps) <= GP3_MIBPS_PER_IOPS * iops


def ceil(x):
    return int(D(x).to_integral_value(rounding=ROUND_CEILING))


def decide(size, observed_peak_iops=None, observed_peak_mibps=None):
    """Pre-registered decision rule. Returns the decision and the gp3 settings it is based on."""
    p = gp2_performance(size)
    before = gp2_cost(size)
    if observed_peak_iops is None or observed_peak_mibps is None:
        need_iops, need_mibps, basis = p["peak_iops"], p["peak_mibps"], "gp2_max_performance"
    else:
        need_iops = max(observed_peak_iops, min(ceil(observed_peak_iops * HEADROOM), p["peak_iops"]))
        need_mibps = max(observed_peak_mibps, min(ceil(observed_peak_mibps * HEADROOM), p["peak_mibps"]))
        basis = "observed_peak_x1.2_capped_at_gp2"
    iops, mibps = max(GP3_FREE_IOPS, need_iops), max(GP3_FREE_MIBPS, need_mibps)
    after = gp3_cost(size, iops, mibps)
    base_covers = need_iops <= GP3_FREE_IOPS and need_mibps <= GP3_FREE_MIBPS
    if after >= before:
        decision, code = "keep", "ebs-gp3-no-saving"
    elif basis == "gp2_max_performance" and p["baseline_iops"] > GP3_FREE_IOPS:
        decision, code = "hold", "ebs-gp3-usage-missing"
    elif base_covers:
        decision, code = "candidate", "ebs-gp3-base-covers"
    else:
        decision, code = "candidate", "ebs-gp3-with-provisioned"
    return {"size_gib": size, "basis": basis, "gp2": p, "need_iops": need_iops, "need_mibps": need_mibps,
            "gp3_iops": iops, "gp3_mibps": mibps, "gp3_feasible": gp3_feasible(size, iops, mibps),
            "gp2_usd": before, "gp3_usd": after, "saving_usd": before - after,
            "saving_ratio": (before - after) / before, "decision": decision, "code": code}


def q(x, places="0.0001"):
    return str(D(x).quantize(D(places)))


def row(d):
    return {**{k: v for k, v in d.items() if k not in ("gp2_usd", "gp3_usd", "saving_usd", "saving_ratio")},
            "gp2_usd": q(d["gp2_usd"]), "gp3_usd": q(d["gp3_usd"]), "saving_usd": q(d["saving_usd"]), "saving_ratio": q(d["saving_ratio"])}


def load_fixture():
    return json.loads((HERE / "fixture.json").read_text(encoding="utf-8"))


def evaluate():
    grid = []
    for s in SIZES:
        p = gp2_performance(s)
        m = decide(s)
        base = gp3_cost(s)
        grid.append({**row(m), "gp3_base_usd": q(base), "gp3_base_saving_ratio": q((gp2_cost(s) - base) / gp2_cost(s)),
                     "gp3_base_covers_iops": p["peak_iops"] <= GP3_FREE_IOPS, "gp3_base_covers_mibps": p["peak_mibps"] <= GP3_FREE_MIBPS,
                     "throughput_shortfall_mibps": max(0, p["peak_mibps"] - GP3_FREE_MIBPS),
                     "iops_shortfall": max(0, p["peak_iops"] - GP3_FREE_IOPS)})
    # Smallest saving ratio over a dense size grid 1..16,384 GiB (gp3 minimum 1 GiB; gp2 minimum 1 GiB).
    dense = [(s, decide(s)["saving_ratio"]) for s in range(1, 16385)]
    min_size, min_ratio = min(dense, key=lambda t: t[1])
    keep_ranges = []
    for s, r in dense:
        if r <= 0:
            if keep_ranges and keep_ranges[-1][1] == s - 1:
                keep_ranges[-1][1] = s
            else:
                keep_ranges.append([s, s])
    fx = load_fixture()
    cases = [{"id": c["id"], **row(decide(c["size_gib"], c.get("observed_peak_iops"), c.get("observed_peak_mibps")))} for c in fx["cases"]]
    small = [g for g in grid if g["size_gib"] <= 1000]
    return {
        "rates": {k: str(v) for k, v in R.items()}, "rates_source": RATES["source"], "rates_publication": RATES["publicationDate"],
        "assumptions": {"headroom": str(HEADROOM), "saving_target": str(SAVING_TARGET), "sizes_gib": SIZES, "hours_month": 730},
        "grid": grid,
        "dense_scan_1_to_16384": {"min_saving_ratio": q(min_ratio), "at_size_gib": min_size,
                                  "keep_ranges_gib": keep_ranges,
                                  "accepting_3_mibps_shortfall_keep_ranges_gib": [x for x in keep_ranges if x[0] > 170]},
        "fixture_cases": cases,
        "hypotheses": {
            "H1_gp3_base_covers_gp2_up_to_1000": {"result": all(g["gp3_base_covers_iops"] and g["gp3_base_covers_mibps"] for g in small),
                                                 "iops_covered": [g["size_gib"] for g in small if g["gp3_base_covers_iops"]],
                                                 "mibps_covered": [g["size_gib"] for g in small if g["gp3_base_covers_mibps"]]},
            "H2_matched_gp3_saves_10pct_all_sizes": {"result": all(D(g["saving_ratio"]) >= SAVING_TARGET for g in grid),
                                                     "below_target": [g["size_gib"] for g in grid if D(g["saving_ratio"]) < SAVING_TARGET]},
        },
    }


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    print(json.dumps(evaluate(), indent=1, ensure_ascii=False))
