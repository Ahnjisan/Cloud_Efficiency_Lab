"""Experiment 054: summarise measurement.json (local minikube) and judge the pre-registered hypotheses. No AWS calls."""
from pathlib import Path
import json
import statistics
import sys

HERE = Path(__file__).resolve().parent
TOLERATIONS = (300, 30)
IMAGES = ("busybox:1.37", "python:3.13-slim")


def load():
    return json.loads((HERE / "measurement.json").read_text(encoding="utf-8"))


def agg(xs):
    xs = [x for x in xs if x is not None]
    if not xs:
        return {"n": 0}
    return {"n": len(xs), "mean": round(statistics.fmean(xs), 2), "median": round(statistics.median(xs), 2), "min": min(xs), "max": max(xs)}


def summarise(m):
    a = {}
    for tol in TOLERATIONS:
        rs = [r for r in m["results"] if r.get("part") == "A" and r.get("toleration_s") == tol and "error" not in r]
        jobs = lambda prefix, key: [j.get(key) for r in rs for n, j in r["jobs"].items() if n.startswith(prefix)]
        a[str(tol)] = {
            "ok_reps": len(rs), "errors": sum(1 for r in m["results"] if r.get("part") == "A" and r.get("arg") == tol and "error" in r),
            "node_notready_after_s": agg([r["node_notready_after_s"] for r in rs]),
            "web_replacement_ready_after_s": agg([r["web_replacement_ready_after_s"] for r in rs]),
            "web_replacement_values": [r["web_replacement_ready_after_s"] for r in rs],
            "last_failure_after_s": agg([r["last_failure_after_s"] for r in rs]),
            "probe_failures": [r["probe_failures"] for r in rs], "probes": [r["probes"] for r in rs],
            "ckpt_restart_after_s": jobs("ckpt", "restart_after_s"), "ckpt_start_step": jobs("ckpt", "start_step"),
            "ckpt_step_before": jobs("ckpt", "step_before"),
            "nockpt_restart_after_s": jobs("nockpt", "restart_after_s"), "nockpt_start_step": jobs("nockpt", "start_step"),
        }
    b = {}
    for img in IMAGES:
        for cached in (False, True):
            rs = [r for r in m["results"] if r.get("part") == "B" and r.get("image") == img and r.get("cached") == cached and r.get("ready")]
            b[f"{img}|{'cached' if cached else 'uncached'}"] = {"ready_after_s": agg([r["ready_after_s"] for r in rs]),
                                                                "values": [r["ready_after_s"] for r in rs], "pull_s": [r["pull_s"] for r in rs]}
    return a, b


def evaluate():
    m = load()
    a, b = summarise(m)
    v300, v30 = a["300"]["web_replacement_values"], a["30"]["web_replacement_values"]
    lf300, lf30 = a["300"]["last_failure_after_s"], a["30"]["last_failure_after_s"]
    pairs = {img: list(zip(b[f"{img}|uncached"]["values"], b[f"{img}|cached"]["values"])) for img in IMAGES}
    diff = {img: [round(u - c, 2) for u, c in pairs[img]] for img in IMAGES}
    return {
        "env": m["env"], "node_monitor_grace_period": m.get("node_monitor_grace_period"), "reps": m["reps"],
        "reclaim_node_kept": a, "pod_start": b, "uncached_minus_cached_s": diff,
        "hypotheses": {
            "H1_300_ge_300s_and_30_le_120s": {
                "result": bool(v300 and v30 and len(v300) == m["reps"] and len(v30) == m["reps"]
                               and all(x is not None and x >= 300 for x in v300) and all(x is not None and x <= 120 for x in v30)),
                "t300": v300, "t30": v30},
            "H2_last_failure_differs_le_10s": {
                "result": bool(lf300.get("n") and lf30.get("n") and abs(lf300["mean"] - lf30["mean"]) <= 10),
                "mean_300": lf300.get("mean"), "mean_30": lf30.get("mean")},
            "H3_python_uncached_ge_10s_busybox_le_5s": {
                "result": bool(diff["python:3.13-slim"] and all(d >= 10 for d in diff["python:3.13-slim"])
                               and diff["busybox:1.37"] and statistics.fmean(diff["busybox:1.37"]) <= 5),
                "diff": diff},
        },
    }


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    print(json.dumps(evaluate(), indent=1, ensure_ascii=False))
