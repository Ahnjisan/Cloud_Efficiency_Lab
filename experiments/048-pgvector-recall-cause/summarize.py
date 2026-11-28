"""Experiment 048: merge the raw step JSON into measurement.json and compute recall, miss breakdown and hypothesis verdicts.

  py -3 -B summarize.py --collect     # raw step files (outside the repo) -> measurement.json
  py -3 -B summarize.py > result.json # measurement.json -> result.json
"""
from pathlib import Path
import json
import statistics
import sys

HERE = Path(__file__).resolve().parent
RAW = Path.home() / "Documents" / "cloud-efficiency-raw" / "048"
STEPS = {"cluster": "run_cluster_50000", "mix": "run_mix_50000", "cleanup": "cleanup"}
K = 10


def collect():
    out = {}
    for key, name in STEPS.items():
        p = RAW / f"{name}.json"
        out[key] = json.loads(p.read_text(encoding="utf-8")) if p.exists() else None
    return out


def from_hist(hist):
    """Recall and miss breakdown from a per-query overlap histogram (index = number of true neighbours returned)."""
    n = sum(hist)
    missing = sum((K - k) * c for k, c in enumerate(hist))
    rest = n - hist[0]
    return {"recall": round(1 - missing / (K * n), 4), "zero_overlap_queries": hist[0],
            "deficit_share_from_zero_overlap": None if missing == 0 else round(K * hist[0] / missing, 4),
            "recall_excluding_zero_overlap": None if rest == 0 else round(sum(k * c for k, c in enumerate(hist)) / (K * rest), 4)}


def config_row(c):
    if "search" not in c or not c["search"]:
        return {"m": c["m"], "ef_construction": c["ef_construction"], "parallel_workers": c["parallel_workers"], "status": c.get("status")}
    lat = c["latency_ef40_1client"]
    return {"m": c["m"], "ef_construction": c["ef_construction"], "parallel_workers": c["parallel_workers"],
            "index_build_s": c["index_build_s"], "index_bytes": c["index_bytes"], "plan_uses_hnsw": c["plan_uses_hnsw"],
            "p50_ms": round(statistics.median(r["p50_ms"] for r in lat), 3), "p95_ms": round(statistics.median(r["p95_ms"] for r in lat), 3),
            "p95_min_ms": min(r["p95_ms"] for r in lat), "p95_max_ms": max(r["p95_ms"] for r in lat),
            "search": {ef: {**from_hist(s["overlap_hist"]), "queries_all_results_in_other_cluster": s["queries_all_results_in_other_cluster"],
                            "queries_with_fewer_than_k_results": s["queries_with_fewer_than_k_results"],
                            "kth_distance_rel_error_median": s["kth_distance_rel_error_median"],
                            "kth_distance_rel_error_p95": s["kth_distance_rel_error_p95"]} for ef, s in c["search"].items()}}


def table(step):
    if not step:
        return None
    return {"dataset": step["dataset"], "vectors": step["vectors"], "versions": step.get("versions"), "same_truth_as_047": step.get("same_truth_as_047"),
            "truth": step.get("truth"), "timings_s": step.get("timings_s"), "configs": {k: config_row(c) for k, c in step["configs"].items()}}


def evaluate(m):
    t = {k: table(m.get(k)) for k in ("cluster", "mix")}
    cfg = (t["cluster"] or {}).get("configs", {})
    at = lambda label, ef, field: cfg[label]["search"][str(ef)][field] if label in cfg and "search" in cfg[label] else None
    base, serial = at("base", 40, "recall"), at("serial", 40, "recall")
    h1 = None if base is None or serial is None else round(abs(serial - base), 4)
    h2 = at("m32_efc200", 40, "recall")
    share, z40, z1000 = at("serial", 40, "deficit_share_from_zero_overlap"), at("serial", 40, "zero_overlap_queries"), at("serial", 1000, "zero_overlap_queries")
    h3 = None if share is None or z40 is None or z1000 is None else bool(share >= 0.5 and z1000 >= z40 / 2)
    reach = sorted((c["index_build_s"], label) for label, c in cfg.items() if "search" in c and c["search"]["40"]["recall"] >= 0.95)
    return {
        "tables": t, "cleanup": m.get("cleanup"),
        "configs_reaching_0.95_at_ef40": [label for _, label in reach],
        "hypotheses": {
            "H1_parallel_build_not_the_cause": {"result": None if h1 is None else h1 < 0.03, "recall_parallel": base, "recall_serial": serial, "difference": h1},
            "H2_m32_efc200_reaches_0.95": {"result": None if h2 is None else h2 >= 0.95, "recall": h2},
            "H3_reachability_not_search_width": {"result": h3, "deficit_share_from_zero_overlap": share, "zero_overlap_at_ef40": z40,
                                                 "zero_overlap_at_ef1000": z1000},
        },
    }


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    if "--collect" in sys.argv:
        (HERE / "measurement.json").write_text(json.dumps(collect(), indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
        print("measurement.json written")
    else:
        print(json.dumps(evaluate(json.loads((HERE / "measurement.json").read_text(encoding="utf-8"))), indent=1, ensure_ascii=False))
