"""Post-hoc (after the pre-registered run): does the job restart while the stopped node object still exists if the Job has
no podFailurePolicy (default podReplacementPolicy TerminatingOrFailed)? Same reclaim as part A, toleration 30 s.
Writes measurement_posthoc_job.json. Usage: py -3 -B measure_posthoc_job.py [reps]"""
import json
import sys
import time

import measure as m



def start_jobs(tag, tol):
    tmpl = (m.HERE / "k8s" / "job-no-failure-policy.yaml.tmpl").read_text(encoding="utf-8")
    names = {f"ckpt-{tag}": "1", f"nockpt-{tag}": "0"}
    for name, ck in names.items():
        m.k("delete", "job", name, "--ignore-not-found", "--wait=true")
        m.k("apply", "-f", "-", inp=tmpl.replace("__NAME__", name).replace("__CKPT__", ck).replace("__TOL__", str(tol)))
    m.wait(lambda: all(any(p["phase"] == "Running" and p["node"] == m.WORKER for p in m.pods(f"app={n}")) for n in names), 120)
    return list(names)


m.start_jobs = start_jobs
reps = int(sys.argv[1]) if len(sys.argv) > 1 else 2
out = {"started": time.strftime("%Y-%m-%dT%H:%M:%S%z"), "posthoc": True, "toleration_s": 30, "job_template": "k8s/job-no-failure-policy.yaml.tmpl",
       "results": []}
for r in range(1, reps + 1):
    try:
        rec = m.reclaim_rep(30, 100 + r)
    except Exception as e:
        rec = {"rep": r, "error": str(e)}
        if not m.node_ready(m.WORKER):
            m.restore_worker()
    out["results"].append(rec)
out["log"] = m.LOG
(m.HERE / "measurement_posthoc_job.json").write_text(json.dumps(out, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
