"""Experiment 054 (follow-up of 051) on a 2-node minikube cluster (profile spot054).

Part A - reclaim with the Node object kept: `docker stop` of the worker only (no `kubectl delete node`), with the
NoExecute tolerationSeconds of web and job pods set to 300 (Kubernetes default) or 30.
Part B - pod start time on the worker with the image cached vs removed (crictl rmi) for busybox and python-slim.
Writes measurement.json. Usage: py -3 -B measure.py [reps]
"""
from pathlib import Path
import json
import re
import subprocess
import sys
import time

HERE = Path(__file__).resolve().parent
CTX, CP, WORKER = "spot054", "spot054", "spot054-m02"
WAIT_PROGRESS_S = 35
TOLERATIONS = (300, 30)
IMAGES = ("busybox:1.37", "python:3.13-slim")
LOG = []


def sh(*args, check=True, timeout=300, inp=None):
    r = subprocess.run(list(args), capture_output=True, text=True, encoding="utf-8", timeout=timeout, input=inp)
    if check and r.returncode:
        raise RuntimeError(f"{args}: {r.stderr.strip()}")
    return r.stdout


def k(*args, check=True, timeout=300, inp=None):
    return sh("kubectl", "--context", CTX, *args, check=check, timeout=timeout, inp=inp)


def uptime():
    return float(sh("docker", "exec", CP, "cat", "/proc/uptime").split()[0])


def note(msg):
    LOG.append(f"{time.strftime('%H:%M:%S')} {msg}")
    print(LOG[-1], flush=True)


def pods(label):
    out = []
    for p in json.loads(k("get", "pods", "-l", label, "-o", "json"))["items"]:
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


def node_ready(name):
    n = json.loads(k("get", "node", name, "-o", "json", check=False) or "{}")
    if not n:
        return False
    ready = any(c["type"] == "Ready" and c["status"] == "True" for c in n["status"]["conditions"])
    return ready and not n["spec"].get("unschedulable")


def apply_base(tol):
    k("apply", "-f", "-", inp=(HERE / "k8s" / "base.yaml.tmpl").read_text(encoding="utf-8").replace("__TOL__", str(tol)))
    k("rollout", "status", "deployment/web", "--timeout=180s", timeout=200)
    for name in ("prober", "ckpt-store"):
        k("wait", "--for=condition=Ready", f"pod/{name}", "--timeout=120s", timeout=150)


def spread_web():
    k("rollout", "restart", "deployment/web")
    k("rollout", "status", "deployment/web", "--timeout=180s", timeout=200)
    if not wait(lambda: sorted(p["node"] for p in pods("app=web") if p["ready"]) == [CP, WORKER], 120):
        raise RuntimeError(f"web not spread: {pods('app=web')}")


def start_jobs(tag, tol):
    names = {f"ckpt-{tag}": "1", f"nockpt-{tag}": "0"}
    tmpl = (HERE / "k8s" / "job.yaml.tmpl").read_text(encoding="utf-8")
    for name, ck in names.items():
        k("delete", "job", name, "--ignore-not-found", "--wait=true")
        k("apply", "-f", "-", inp=tmpl.replace("__NAME__", name).replace("__CKPT__", ck).replace("__TOL__", str(tol)))
    wait(lambda: all(any(p["phase"] == "Running" and p["node"] == WORKER for p in pods(f"app={n}")) for n in names), 120)
    return list(names)


def last_step(name):
    p = [x for x in pods(f"app={name}") if x["phase"] == "Running"]
    if not p:
        return None, None, []
    steps = [int(l.split("step=")[1]) for l in k("logs", p[0]["name"], check=False).splitlines() if "step=" in l]
    return (steps[-1] if steps else 0), p[0]["node"], [x["name"] for x in pods(f"app={name}")]


def replacement_start(name, old):
    for p in pods(f"app={name}"):
        if p["name"] in old or p["phase"] not in ("Running", "Succeeded"):
            continue
        for l in k("logs", p["name"], check=False).splitlines():
            if "start=" in l:
                t, rest = l.split(" ", 1)
                return {"pod": p["name"], "node": p["node"], "uptime": float(t), "start_step": int(rest.split("start=")[1].split()[0])}
    return None


def restore_worker():
    sh("docker", "start", WORKER)
    ip = sh("docker", "inspect", "-f", "{{range .NetworkSettings.Networks}}{{.IPAddress}}{{end}}", CP).strip()
    sh("docker", "exec", WORKER, "sh", "-c",
       f"grep -q control-plane.minikube.internal /etc/hosts || echo '{ip} control-plane.minikube.internal' >> /etc/hosts")
    return wait(lambda: node_ready(WORKER), 240, 2)


def reclaim_rep(tol, r):
    tag = f"t{tol}-{r}"
    apply_base(tol)
    spread_web()
    jobs = start_jobs(tag, tol)
    time.sleep(WAIT_PROGRESS_S)
    before = {}
    for j in jobs:
        step, node, names = last_step(j)
        before[j] = {"step_before": step, "node_before": node, "pods_before": names}
    window = tol + 150
    wall0, t0 = time.time(), uptime()
    note(f"{tag}: stop worker at uptime {t0:.2f}")
    sh("docker", "stop", "-t", "0", WORKER)
    t_notready = web_back = None
    job_back = {}
    while time.time() - wall0 < window:
        if t_notready is None and not node_ready(WORKER):
            t_notready = uptime()
        live = [p for p in pods("app=web") if p["ready"] and p["node"] == CP]
        if web_back is None and len(live) == 2:
            web_back = uptime()
        for j in jobs:
            if j not in job_back:
                s = replacement_start(j, before[j]["pods_before"])
                if s:
                    job_back[j] = s
        if web_back is not None and len(job_back) == len(jobs):
            break
        time.sleep(1.0)
    t_end = uptime()
    rows = []
    for l in k("logs", "prober", f"--since={int(time.time() - wall0) + 20}s", check=False).splitlines():
        parts = l.split()
        if len(parts) >= 2:
            rows.append((float(parts[0]), parts[1] == "ok"))
    probes = [x for x in rows if t0 <= x[0] <= t_end]
    fails = [x[0] for x in probes if not x[1]]
    rec = {"part": "A", "toleration_s": tol, "rep": r, "t0_uptime": round(t0, 2), "window_s": window,
           "node_notready_after_s": round(t_notready - t0, 2) if t_notready else None,
           "web_replacement_ready_after_s": round(web_back - t0, 2) if web_back else None,
           "probes": len(probes), "probe_failures": len(fails),
           "first_failure_after_s": round(fails[0] - t0, 2) if fails else None,
           "last_failure_after_s": round(fails[-1] - t0, 2) if fails else None,
           "jobs": {j: {**before[j], **({"restart_after_s": round(job_back[j]["uptime"] - t0, 2), "start_step": job_back[j]["start_step"],
                                          "resumed_on": job_back[j]["node"]} if j in job_back else {"restart_after_s": None})}
                    for j in jobs}}
    note(f"{tag}: {json.dumps(rec)}")
    rec["worker_restored"] = restore_worker()
    for j in jobs:
        k("delete", "job", j, "--ignore-not-found", "--wait=false")
    wait(lambda: not any(p["deleting"] for p in pods("app=web")), 120)
    return rec


def pull_seconds(pod):
    ev = k("get", "events", "--field-selector", f"involvedObject.name={pod}", "-o", "json", check=False)
    for e in json.loads(ev or '{"items": []}')["items"]:
        m = re.search(r"Successfully pulled image .*? in ([0-9.]+)(ms|s)", e.get("message", ""))
        if m:
            return float(m.group(1)) / (1000 if m.group(2) == "ms" else 1)
        if "already present on machine" in e.get("message", ""):
            return 0.0
    return None


def start_rep(image, cached, r):
    name = f"start-{image.split(':')[0].replace('.', '')}-{'c' if cached else 'u'}-{r}"
    if not cached:
        sh("docker", "exec", WORKER, "crictl", "rmi", f"docker.io/library/{image}", check=False)
    manifest = {"apiVersion": "v1", "kind": "Pod", "metadata": {"name": name, "labels": {"app": name}},
                "spec": {"nodeSelector": {"kubernetes.io/hostname": WORKER}, "terminationGracePeriodSeconds": 0,
                         "containers": [{"name": "c", "image": image, "imagePullPolicy": "IfNotPresent",
                                         "command": ["sleep", "3600"], "resources": {"limits": {"memory": "64Mi"}}}]}}
    t0 = time.time()
    k("apply", "-f", "-", inp=json.dumps(manifest))
    ok = wait(lambda: any(p["ready"] for p in pods(f"app={name}")), 300, 0.25)
    t = time.time() - t0
    rec = {"part": "B", "image": image, "cached": cached, "rep": r, "ready": ok, "ready_after_s": round(t, 2), "pull_s": pull_seconds(name)}
    note(json.dumps(rec))
    k("delete", "pod", name, "--wait=true", "--grace-period=0", check=False)
    return rec


def main():
    reps = int(sys.argv[1]) if len(sys.argv) > 1 else 3
    parts = sys.argv[2:] or ["A", "B"]
    out = {"started": time.strftime("%Y-%m-%dT%H:%M:%S%z"), "reps": reps, "parts": parts, "wait_progress_s": WAIT_PROGRESS_S,
           "env": {"server_version": json.loads(k("version", "-o", "json"))["serverVersion"]["gitVersion"],
                   "docker": sh("docker", "version", "--format", "{{.Server.Version}}").strip()},
           "node_monitor_grace_period": sh("docker", "exec", CP, "sh", "-c",
                                           "grep -o 'node-monitor-grace-period=[^ ]*' /etc/kubernetes/manifests/kube-controller-manager.yaml || echo default",
                                           check=False).strip(),
           "results": []}
    path = HERE / "measurement.json"
    jobs = []
    if "A" in parts:
        jobs += [("A", tol, r) for tol in TOLERATIONS for r in range(1, reps + 1)]
    if "B" in parts:
        jobs += [("B", img, r) for img in IMAGES for r in range(1, reps + 1)]
    for kind, a, r in jobs:
        try:
            if kind == "A":
                out["results"].append(reclaim_rep(a, r))
            else:
                out["results"].append(start_rep(a, False, r))
                out["results"].append(start_rep(a, True, r))
        except Exception as e:
            note(f"{kind} {a} {r} failed: {e}")
            out["results"].append({"part": kind, "arg": a, "rep": r, "error": str(e)})
            if kind == "A" and not node_ready(WORKER):
                restore_worker()
        out["log"] = LOG
        path.write_text(json.dumps(out, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
    out["finished"] = time.strftime("%Y-%m-%dT%H:%M:%S%z")
    path.write_text(json.dumps(out, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
