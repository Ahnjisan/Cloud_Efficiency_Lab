"""Experiment 047: merge the per-step raw JSON into measurement.json and compute medians and hypothesis verdicts.

  py -3 -B summarize.py --collect     # raw step files (outside the repo) -> measurement.json
  py -3 -B summarize.py > result.json # measurement.json -> result.json
"""
from pathlib import Path
import json
import statistics
import sys

HERE = Path(__file__).resolve().parent
RAW = Path.home() / "Documents" / "cloud-efficiency-raw" / "047"
STEPS = ("pg_50000", "pg_200000", "pg_lowmem_200000", "es_50000", "es_200000", "pg_50000_mix", "es_50000_mix", "cleanup")


def collect():
    out = {}
    for s in STEPS:
        p = RAW / f"{s}.json"
        out[s] = json.loads(p.read_text(encoding="utf-8")) if p.exists() else None
    for v in out.values():
        if isinstance(v, dict) and "env" in v:
            v["env"].pop("cpu", None)          # keep hardware strings generic in the repository
    return out


def median_run(runs):
    """Median across repeats for each metric, plus the p95 range."""
    keys = [k for k in runs[0] if k != "n"]
    out = {k: round(statistics.median(r[k] for r in runs), 3) for k in keys}
    out["p95_min_ms"], out["p95_max_ms"] = min(r["p95_ms"] for r in runs), max(r["p95_ms"] for r in runs)
    out["repeats"] = len(runs)
    return out


def table(step):
    if not step:
        return None
    runs = {k: median_run(v) for k, v in step["latency"]["runs"].items()}
    return {"engine": step["engine"], "dataset": step.get("dataset"), "vectors": step["vectors"], "memory": step["memory"], "recall": step.get("recall"),
            "timings_s": step.get("timings_s"), "sizes_bytes": step.get("sizes_bytes"), "versions": step.get("versions"),
            "container_memory": step["latency"].get("container_memory"), "plan_uses_hnsw": step["latency"].get("plan_uses_hnsw"), "latency": runs}


def ratio(a, b):
    return None if a is None or b is None else round(a / b, 3)


def evaluate(m):
    t = {k: table(m.get(k)) for k in STEPS if k != "cleanup"}
    get = lambda step, key, field="p95_ms": None if not t.get(step) else t[step]["latency"][key][field]
    h1_recall = None if not t["pg_50000"] else t["pg_50000"]["recall"]["40"]
    h1_p95 = get("pg_50000", "40|1")
    pg8, es8 = get("pg_200000", "40|8"), get("es_200000", "40|8")
    h2 = None if pg8 is None or es8 is None else max(pg8, es8) / min(pg8, es8)
    low, base = get("pg_lowmem_200000", "40|1"), get("pg_200000", "40|1")
    h3 = ratio(low, base)
    verdict = lambda cond: None if cond is None else bool(cond)
    return {
        "tables": t, "cleanup": m.get("cleanup"),
        "hypotheses": {
            "H1_pg_50k_recall_ge_0.95_and_p95_lt_50ms": {"result": verdict(None if h1_recall is None else h1_recall >= 0.95 and h1_p95 < 50),
                                                       "recall": h1_recall, "p95_ms": h1_p95},
            "H2_p95_within_2x_at_200k_8_clients": {"result": verdict(None if h2 is None else h2 <= 2), "pgvector_p95_ms": pg8,
                                                   "elasticsearch_p95_ms": es8, "ratio": None if h2 is None else round(h2, 3)},
            "H3_lowmem_p95_ge_3x": {"result": verdict(None if h3 is None else h3 >= 3), "p95_1g_ms": low, "p95_4g_ms": base, "ratio": h3},
        },
    }


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    if "--collect" in sys.argv:
        (HERE / "measurement.json").write_text(json.dumps(collect(), indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
        print("measurement.json written")
    else:
        print(json.dumps(evaluate(json.loads((HERE / "measurement.json").read_text(encoding="utf-8"))), indent=1, ensure_ascii=False))
