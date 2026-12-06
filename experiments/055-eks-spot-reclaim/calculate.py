"""Experiment 055: summarise measurement.json (real EKS, Seoul) and judge the pre-registered hypotheses. No AWS calls."""
from pathlib import Path
import json
import statistics
import sys

HERE = Path(__file__).resolve().parent
EVENTS = ("instance_shutting_down", "instance_terminated", "node_cordoned", "node_notready", "node_deleted",
          "web_target_pod_deleting", "web_two_ready_elsewhere", "new_node_registered", "new_node_ready")


def load():
    return json.loads((HERE / "measurement.json").read_text(encoding="utf-8"))


def agg(xs):
    xs = [x for x in xs if x is not None]
    if not xs:
        return {"n": 0}
    return {"n": len(xs), "mean": round(statistics.fmean(xs), 1), "min": min(xs), "max": max(xs)}


def main_block_end(offsets, gap=20.0):
    """End of the first failure block: the last failure before a gap longer than `gap` seconds."""
    if not offsets:
        return None
    end = offsets[0]
    for x in offsets[1:]:
        if x - end > gap:
            break
        end = x
    return end


def summarise(results, mode):
    rs = [r for r in results if r.get("mode") == mode and "error" not in r]
    ev = {e: [r["events_s"].get(e) for r in rs] for e in EVENTS}
    return {
        "ok_reps": len(rs), "errors": sum(1 for r in results if r.get("mode") == mode and "error" in r),
        "events_s": ev, "events_agg": {e: agg(v) for e, v in ev.items()},
        "probes": [r["probes"] for r in rs], "probe_failures": [r["probe_failures"] for r in rs],
        "failure_pct": [round(100 * r["probe_failures"] / r["probes"], 2) if r["probes"] else None for r in rs],
        "first_failure_s": [r["first_failure_s"] for r in rs], "last_failure_s": [r["last_failure_s"] for r in rs],
        "main_block_end_s": [main_block_end(r["failure_offsets_s"]) for r in rs],
        "job_restart_s": {j: [r["jobs"].get(j, {}).get("restart_after_s") for r in rs] for j in ("pfp", "def")},
        "job_start_step": {j: [r["jobs"].get(j, {}).get("start_step") for r in rs] for j in ("pfp", "def")},
        "job_step_before": {j: [r["jobs"].get(j, {}).get("step_before") for r in rs] for j in ("pfp", "def")},
        "pull": [r.get("pull_on_new_node") for r in rs],
        "fis_state": [r.get("fis_state") for r in rs if "fis_state" in r],
    }


def evaluate():
    m = load()
    modes = sorted({r["mode"] for r in m["results"]})
    s = {mode: summarise(m["results"], mode) for mode in modes}
    x, f = s.get("X"), s.get("F")
    reps = 3
    h1 = bool(x and x["ok_reps"] == reps and all(v is not None and v <= 120 for v in x["events_s"]["node_deleted"]))
    h2 = bool(f and f["ok_reps"] == reps and all(p is not None and p <= 1.0 for p in f["failure_pct"]))
    h3 = bool(x and x["ok_reps"] == reps and all(v is not None and v <= 120 for v in x["events_s"]["web_two_ready_elsewhere"]))
    fis = json.loads((HERE / "fis_actions.json").read_text(encoding="utf-8"))
    if f:
        off = [fis["notice_offset_s"][str(r["rep"])] for r in m["results"] if r.get("mode") == "F" and "error" not in r]
        f["notice_offset_s"] = off
        f["events_after_notice_s"] = {e: [round(v - o, 1) if v is not None else None for v, o in zip(f["events_s"][e], off)]
                                      for e in EVENTS}
    x30_needed = bool(x and any(v is None or v > 150 for v in x["events_s"]["node_deleted"]))
    return {"server_version": m.get("server_version"), "window_s": m.get("window_s"), "summary": s,
            "condition_X30_needed": x30_needed,
            "hypotheses": {"H1_X_node_deleted_le_120s": h1, "H2_F_failures_le_1pct": h2, "H3_X_web_two_ready_le_120s": h3}}


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    print(json.dumps(evaluate(), indent=1, ensure_ascii=False))
