"""Experiment 051 local Spot-reclaim simulation on a 2-node minikube cluster (profile spot051).

Modes per repetition:
  drain  - `kubectl drain` of the worker (what a node termination handler does with the 2-minute notice)
  abrupt - `docker stop` of the worker container + immediate `kubectl delete node` (instance gone, cloud controller removes the node)
Measures web relocation time, failed probe requests, and whether the long jobs resume. Writes measurement.json.
Usage: py -3 -B measure.py [reps] [modes...]
"""
from pathlib import Path
import json
import os
import subprocess
import sys
import time

HERE = Path(__file__).resolve().parent
CTX, CP, WORKER = "spot051", "spot051", "spot051-m02"
WAIT_PROGRESS_S, WINDOW_S = 35, 240
LOG = []


def sh(*args, check=True, timeout=300):
    r = subprocess.run(list(args), capture_output=True, text=True, encoding="utf-8", timeout=timeout)
    if check and r.returncode:
        raise RuntimeError(f"{args}: {r.stderr.strip()}")
    return r.stdout


def k(*args, check=True, timeout=300):
    return sh("kubectl", "--context", CTX, *args, check=check, timeout=timeout)


def uptime():
    return float(sh("docker", "exec", CP, "cat", "/proc/uptime").split()[0])


def note(msg):
    LOG.append(f"{time.strftime('%H:%M:%S')} {msg}")
    print(LOG[-1], flush=True)


def pods(label):
    items = json.loads(k("get", "pods", "-l", label, "-o", "json"))["items"]
    out = []
    for p in items:
        ready = any(c["type"] == "Ready" and c["status"] == "True" for c in p["status"].get("conditions", []))
        out.append({"name": p["metadata"]["name"], "node": p["spec"].get("nodeName"), "phase": p["status"].get("phase"),
                    "ready": ready and not p["metadata"].get("deletionTimestamp"), "deleting": bool(p["metadata"].get("deletionTimestamp"))})
    return out


def wait(pred, timeout, step=1.0):
    end = time.time() + timeout
    while time.time() < end:
        if pred():
            return True
        time.sleep(step)
    return False


def worker_ready():
    nodes = json.loads(k("get", "nodes", "-o", "json"))["items"]
    for n in nodes:
        if n["metadata"]["name"] == WORKER:
            ready = any(c["type"] == "Ready" and c["status"] == "True" for c in n["status"]["conditions"])
            return ready and not n["spec"].get("unschedulable")
    return False


def spread_web():
    k("rollout", "restart", "deployment/web")
    k("rollout", "status", "deployment/web", "--timeout=180s", timeout=200)
    ok = wait(lambda: sorted(p["node"] for p in pods("app=web") if p["ready"] and not p["deleting"]) == [CP, WORKER], 120)
    if not ok:
        raise RuntimeError(f"web not spread over both nodes: {pods('app=web')}")
    return ok


def start_jobs(tag):
    names = {f"ckpt-{tag}": "1", f"nockpt-{tag}": "0"}
    tmpl = (HERE / "k8s" / "job.yaml.tmpl").read_text(encoding="utf-8")
    for name, ck in names.items():
        k("delete", "job", name, "--ignore-not-found", "--wait=true")
        subprocess.run(["kubectl", "--context", CTX, "apply", "-f", "-"], input=tmpl.replace("__NAME__", name).replace("__CKPT__", ck),
                       text=True, encoding="utf-8", check=True, capture_output=True)
    wait(lambda: all(any(p["phase"] == "Running" for p in pods(f"app={n}")) for n in names), 120)
    return list(names)


def last_step(name):
    p = [x for x in pods(f"app={name}") if x["phase"] == "Running"]
    if not p:
        return None, None
    lines = k("logs", p[0]["name"], check=False).strip().splitlines()
    steps = [int(l.split("step=")[1]) for l in lines if "step=" in l]
    return (steps[-1] if steps else 0), p[0]["node"]


def interrupt(mode):
    if mode == "drain":
        sh("kubectl", "--context", CTX, "drain", WORKER, "--ignore-daemonsets", "--delete-emptydir-data", "--timeout=120s", timeout=150)
    else:
        sh("docker", "stop", "-t", "0", WORKER)
        k("delete", "node", WORKER, "--wait=false")


def restore(mode):
    if mode == "drain":
        k("uncordon", WORKER)
    else:
        sh("docker", "start", WORKER)
        # docker regenerates /etc/hosts on restart and drops minikube's control-plane entry; put it back (simulation artefact)
        ip = sh("docker", "inspect", "-f", "{{range .NetworkSettings.Networks}}{{.IPAddress}}{{end}}", CP).strip()
        sh("docker", "exec", WORKER, "sh", "-c",
           f"grep -q control-plane.minikube.internal /etc/hosts || echo '{ip} control-plane.minikube.internal' >> /etc/hosts")
    return wait(worker_ready, 240, 2)


def replacement_start(name, old_pods):
    for p in pods(f"app={name}"):
        if p["name"] in old_pods or p["phase"] not in ("Running", "Succeeded"):
            continue
        lines = k("logs", p["name"], check=False).strip().splitlines()
        for l in lines:
            if "start=" in l:
                t, rest = l.split(" ", 1)
                return {"pod": p["name"], "node": p["node"], "uptime": float(t), "start_step": int(rest.split("start=")[1].split()[0])}
    return None


def probe_lines(since_s):
    out = k("logs", "prober", f"--since={since_s}s", check=False)
    rows = []
    for l in out.strip().splitlines():
        parts = l.split()
        if len(parts) >= 2:
            rows.append((float(parts[0]), parts[1] == "ok", parts[3] if len(parts) > 3 else None))
    return rows


def rep(mode, r):
    tag = f"{mode}-{r}"
    rec = {"mode": mode, "rep": r}
    rec["web_spread_before"] = spread_web()
    jobs = start_jobs(tag)
    time.sleep(WAIT_PROGRESS_S)
    before = {}
    for j in jobs:
        step, node = last_step(j)
        before[j] = {"step_before": step, "node_before": node, "pods_before": [p["name"] for p in pods(f"app={j}")]}
    wall0 = time.time()
    t0 = uptime()
    note(f"{tag}: interrupt at uptime {t0:.2f}, jobs {before}")
    interrupt(mode)
    t_int_done = uptime()
    web_back = None
    job_back = {}
    while time.time() - wall0 < WINDOW_S:
        w = [p for p in pods("app=web") if p["ready"]]
        if web_back is None and len(w) == 2:
            web_back = uptime()
        for j in jobs:
            if j not in job_back:
                s = replacement_start(j, before[j]["pods_before"])
                if s:
                    job_back[j] = s
        if web_back is not None and len(job_back) == len(jobs):
            break
        time.sleep(0.5)
    t_end = uptime()
    time.sleep(2)
    probes = [x for x in probe_lines(int(time.time() - wall0) + 20) if t0 - 5 <= x[0] <= t_end]
    fails = [x[0] for x in probes if not x[1] and x[0] >= t0]
    rec.update({
        "t0_uptime": round(t0, 2), "interrupt_command_s": round(t_int_done - t0, 2),
        "web_two_ready_after_s": round(web_back - t0, 2) if web_back else None,
        "web_nodes_after": sorted(p["node"] for p in pods("app=web") if p["ready"]),
        "probes": len([x for x in probes if x[0] >= t0]), "probe_failures": len(fails),
        "failure_window_s": round(fails[-1] - fails[0] + 0.2, 2) if fails else 0.0,
        "first_failure_after_s": round(fails[0] - t0, 2) if fails else None,
        "jobs": {j: {**before[j], **({"resumed_on": job_back[j]["node"], "restart_after_s": round(job_back[j]["uptime"] - t0, 2),
                                       "start_step": job_back[j]["start_step"],
                                       "lost_steps": (before[j]["step_before"] or 0) - job_back[j]["start_step"]} if j in job_back else
                                    {"resumed_on": None})} for j in jobs},
    })
    note(f"{tag}: {json.dumps({k_: v for k_, v in rec.items() if k_ != 'jobs'})}")
    note(f"{tag}: jobs {json.dumps(rec['jobs'])}")
    rec["worker_restored"] = restore(mode)
    for j in jobs:
        k("delete", "job", j, "--ignore-not-found", "--wait=false")
    return rec


def main():
    reps = int(sys.argv[1]) if len(sys.argv) > 1 else 3
    modes = sys.argv[2:] or ["drain", "abrupt"]
    first = int(os.environ.get("REP_START", "1"))          # to continue a run after a failed repetition
    out_name = os.environ.get("OUT", "measurement.json")
    env = {"kubectl_client": sh("kubectl", "version", "--client", "-o", "json"), "server": k("version", "-o", "json"),
           "nodes": k("get", "nodes", "-o", "wide"), "docker": sh("docker", "version", "--format", "{{.Server.Version}}").strip()}
    out = {"started": time.strftime("%Y-%m-%dT%H:%M:%S%z"), "reps": reps, "modes": modes, "wait_progress_s": WAIT_PROGRESS_S,
           "window_s": WINDOW_S, "results": []}
    path = HERE / out_name
    for mode in modes:
        for r in range(first, first + reps):
            try:
                out["results"].append(rep(mode, r))
            except Exception as e:  # record and continue
                note(f"{mode}-{r} failed: {e}")
                out["results"].append({"mode": mode, "rep": r, "error": str(e)})
                try:
                    restore(mode)
                except Exception as e2:
                    note(f"restore failed: {e2}")
            out["log"] = LOG
            out["env"] = {"server_version": json.loads(env["server"])["serverVersion"]["gitVersion"], "docker": env["docker"],
                          "kubectl_client": json.loads(env["kubectl_client"])["clientVersion"]["gitVersion"]}
            path.write_text(json.dumps(out, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
    out["finished"] = time.strftime("%Y-%m-%dT%H:%M:%S%z")
    path.write_text(json.dumps(out, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
