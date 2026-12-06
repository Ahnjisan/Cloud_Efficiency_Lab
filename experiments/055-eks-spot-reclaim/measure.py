"""Experiment 055: Spot reclaim on a real EKS cluster (cluster.yaml, Seoul).

X - abrupt: `ec2 terminate-instances` on the target Spot instance.
F - 2-minute notice: FIS `aws:ec2:send-spot-instance-interruptions` (PT2M) on the target Spot instance.
X30 - X with tolerationSeconds 30 (run only if the pre-registered condition holds).

Needs AWS_PROFILE (write access) and KUBECONFIG for the cluster. Writes measurement.json with relative times and
anonymous names only (no account ID, instance ID or node name). Usage: py -3 -B measure.py X F [X30]
"""
from pathlib import Path
import json
import re
import subprocess
import sys
import time

HERE = Path(__file__).resolve().parent
REGION = "ap-northeast-2"
WAIT_PROGRESS_S = 35
WINDOW_S = 450
REPS = 3
FIS_ROLE = "cel055-fis"
PULL_IMAGE = "public.ecr.aws/docker/library/python:3.13-slim"
POLICY = "  podFailurePolicy:\n    rules:\n      - action: Ignore\n        onPodConditions: [{type: DisruptionTarget}]"
LOG = []


def sh(*args, check=True, timeout=300, inp=None):
    r = subprocess.run(list(args), capture_output=True, text=True, encoding="utf-8", timeout=timeout, input=inp)
    if check and r.returncode:
        raise RuntimeError(f"{args[:3]}: {r.stderr.strip()[:300]}")
    return r.stdout


def k(*args, check=True, timeout=120, inp=None):
    return sh("kubectl", *args, check=check, timeout=timeout, inp=inp)


def aws(*args, check=True):
    out = sh("aws", *args, "--region", REGION, "--output", "json", check=check)
    return json.loads(out) if out.strip() else {}


def scrub(text):
    text = re.sub(r"i-[0-9a-f]{8,17}", "<instance>", str(text))
    text = re.sub(r"ip-[0-9-]+\.[a-z0-9.-]*", "<node>", text)
    return re.sub(r"(?<![0-9])[0-9]{12}(?![0-9])", "<account>", text)


def note(msg):
    msg = scrub(msg)
    LOG.append(f"{time.strftime('%H:%M:%S')} {msg}")
    print(LOG[-1], flush=True)


def wait(pred, timeout, step=2.0):
    end = time.time() + timeout
    while time.time() < end:
        if pred():
            return True
        time.sleep(step)
    return False


def nodes():
    out = {}
    for n in json.loads(k("get", "nodes", "-o", "json"))["items"]:
        conds = {c["type"]: c["status"] for c in n["status"].get("conditions", [])}
        out[n["metadata"]["name"]] = {
            "role": n["metadata"]["labels"].get("role"), "ready": conds.get("Ready") == "True",
            "unschedulable": bool(n["spec"].get("unschedulable")),
            "taints": sorted(t["key"] for t in n["spec"].get("taints", [])),
            "instance": n["spec"].get("providerID", "").rsplit("/", 1)[-1]}
    return out


def pods(label):
    out = []
    for p in json.loads(k("get", "pods", "-l", label, "-o", "json"))["items"]:
        ready = any(c["type"] == "Ready" and c["status"] == "True" for c in p["status"].get("conditions", []))
        out.append({"name": p["metadata"]["name"], "node": p["spec"].get("nodeName"), "phase": p["status"].get("phase"),
                    "ready": ready and not p["metadata"].get("deletionTimestamp"),
                    "deleting": bool(p["metadata"].get("deletionTimestamp"))})
    return out


def spot_ready():
    return sorted(n for n, v in nodes().items() if v["role"] == "spot" and v["ready"] and not v["unschedulable"])


def apply_base(tol):
    k("apply", "-f", "-", inp=(HERE / "k8s" / "base.yaml.tmpl").read_text(encoding="utf-8").replace("__TOL__", str(tol)))
    k("rollout", "status", "deployment/web", "--timeout=300s", timeout=320)
    for name in ("prober", "ckpt-store"):
        k("wait", "--for=condition=Ready", f"pod/{name}", "--timeout=300s", timeout=320)


def spread_web():
    k("rollout", "restart", "deployment/web")
    k("rollout", "status", "deployment/web", "--timeout=300s", timeout=320)
    want = spot_ready()
    if not wait(lambda: sorted(p["node"] for p in pods("app=web") if p["ready"]) == want and len(pods("app=web")) == 2, 180):
        raise RuntimeError("web not spread over the two Spot nodes")


def start_jobs(tag, tol, target):
    names = {f"pfp-{tag}": POLICY, f"def-{tag}": ""}
    tmpl = (HERE / "k8s" / "job.yaml.tmpl").read_text(encoding="utf-8")
    for name, policy in names.items():
        k("delete", "job", name, "--ignore-not-found", "--wait=true")
        text = tmpl.replace("__NAME__", name).replace("__TOL__", str(tol)).replace("__TARGET__", target)
        k("apply", "-f", "-", inp=text.replace("__POLICY__\n", policy + "\n" if policy else ""))
    if not wait(lambda: all(any(p["phase"] == "Running" and p["node"] == target for p in pods(f"app={n}")) for n in names), 180):
        raise RuntimeError("jobs not running on target")
    return list(names)


def last_step(name):
    p = [x for x in pods(f"app={name}") if x["phase"] == "Running"]
    steps = [int(l.split("step=")[1]) for l in k("logs", p[0]["name"], check=False).splitlines() if "step=" in l] if p else []
    return (steps[-1] if steps else 0), [x["name"] for x in pods(f"app={name}")]


def replacement(name, old, target):
    for p in pods(f"app={name}"):
        if p["name"] in old or p["phase"] not in ("Running", "Succeeded"):
            continue
        for l in k("logs", p["name"], check=False).splitlines():
            if "start=" in l:
                return {"start_step": int(l.split("start=")[1].split()[0]), "same_node": p["node"] == target}
    return None


def prober_uptime():
    a = time.time()
    u = float(k("exec", "prober", "--", "cut", "-d", " ", "-f1", "/proc/uptime").strip())
    return u, (a + time.time()) / 2


def instance_state(iid):
    r = aws("ec2", "describe-instances", "--instance-ids", iid, check=False)
    try:
        return r["Reservations"][0]["Instances"][0]["State"]["Name"]
    except (KeyError, IndexError, TypeError):
        return None


def ensure_fis_role(account):
    trust = {"Version": "2012-10-17", "Statement": [{"Effect": "Allow", "Principal": {"Service": "fis.amazonaws.com"},
                                                      "Action": "sts:AssumeRole", "Condition": {"StringEquals": {"aws:SourceAccount": account}}}]}
    if sh("aws", "iam", "get-role", "--role-name", FIS_ROLE, check=False).strip() == "":
        sh("aws", "iam", "create-role", "--role-name", FIS_ROLE, "--assume-role-policy-document", json.dumps(trust),
           "--tags", "Key=experiment,Value=055")
        sh("aws", "iam", "attach-role-policy", "--role-name", FIS_ROLE,
           "--policy-arn", "arn:aws:iam::aws:policy/service-role/AWSFaultInjectionSimulatorEC2Access")
        time.sleep(15)
    return f"arn:aws:iam::{account}:role/{FIS_ROLE}"


def fis_template(account, role_arn, iid):
    body = {"description": "cel055 spot interruption", "roleArn": role_arn, "stopConditions": [{"source": "none"}],
            "targets": {"t": {"resourceType": "aws:ec2:spot-instance", "selectionMode": "ALL",
                              "resourceArns": [f"arn:aws:ec2:{REGION}:{account}:instance/{iid}"]}},
            "actions": {"a": {"actionId": "aws:ec2:send-spot-instance-interruptions",
                              "parameters": {"durationBeforeInterruption": "PT2M"}, "targets": {"SpotInstances": "t"}}},
            "tags": {"experiment": "055"}}
    return aws("fis", "create-experiment-template", "--cli-input-json", json.dumps(body))["experimentTemplate"]["id"]


def pull_on(node, tag):
    name = f"pull-{tag.lower()}"
    manifest = {"apiVersion": "v1", "kind": "Pod", "metadata": {"name": name, "labels": {"app": name}},
                "spec": {"nodeName": node, "terminationGracePeriodSeconds": 0,
                         "containers": [{"name": "c", "image": PULL_IMAGE, "command": ["sleep", "600"],
                                         "resources": {"limits": {"memory": "64Mi"}}}]}}
    t0 = time.time()
    k("apply", "-f", "-", inp=json.dumps(manifest))
    ok = wait(lambda: any(p["ready"] for p in pods(f"app={name}")), 300, 0.5)
    rec = {"ready": ok, "ready_after_s": round(time.time() - t0, 2), "pull_s": None}
    for e in json.loads(k("get", "events", "--field-selector", f"involvedObject.name={name}", "-o", "json"))["items"]:
        m = re.search(r"Successfully pulled image .*? in ([0-9.]+)(ms|s)", e.get("message", ""))
        if m:
            rec["pull_s"] = float(m.group(1)) / (1000 if m.group(2) == "ms" else 1)
    k("delete", "pod", name, "--wait=false", "--grace-period=0", check=False)
    return rec


def reclaim(mode, tol, r, account, role_arn):
    tag = f"{mode}-{r}".lower()
    apply_base(tol)
    if not wait(lambda: len(spot_ready()) == 2, 900, 5):
        raise RuntimeError("two Spot nodes not ready")
    spread_web()
    before_nodes = nodes()
    target = spot_ready()[0]
    iid = before_nodes[target]["instance"]
    jobs = start_jobs(tag, tol, target)
    tpl = fis_template(account, role_arn, iid) if mode == "F" else None
    time.sleep(WAIT_PROGRESS_S)
    before = {j: dict(zip(("step_before", "pods_before"), last_step(j))) for j in jobs}
    web_before = [p["name"] for p in pods("app=web")]
    u0, wall0 = prober_uptime()
    if mode == "F":
        exp = aws("fis", "start-experiment", "--experiment-template-id", tpl)["experiment"]["id"]
    else:
        aws("ec2", "terminate-instances", "--instance-ids", iid)
    note(f"{tag}: reclaim started (tol {tol})")
    ev, job_back, last_inst = {}, {}, 0.0

    def mark(key):
        if key not in ev:
            ev[key] = round(time.time() - wall0, 1)

    while time.time() - wall0 < WINDOW_S:
        ns = nodes()
        t = ns.get(target)
        if t is None:
            mark("node_deleted")
        else:
            if t["unschedulable"]:
                mark("node_cordoned")
            if not t["ready"]:
                mark("node_notready")
        if any(v["role"] == "spot" and v["ready"] and n not in before_nodes for n, v in ns.items()):
            mark("new_node_ready")
        if any(v["role"] == "spot" and n not in before_nodes for n, v in ns.items()):
            mark("new_node_registered")
        wp = pods("app=web")
        if any(p["name"] in web_before and p["node"] == target and p["deleting"] for p in wp) or \
                (not any(p["node"] == target for p in wp) and "web_target_pod_deleting" not in ev):
            mark("web_target_pod_deleting")
        if len([p for p in wp if p["ready"] and p["node"] != target]) == 2:
            mark("web_two_ready_elsewhere")
        for j in jobs:
            if j not in job_back:
                s = replacement(j, before[j]["pods_before"], target)
                if s:
                    job_back[j] = {**s, "restart_after_s": round(time.time() - wall0, 1)}
        if time.time() - last_inst > 5:
            last_inst = time.time()
            st = instance_state(iid)
            if st in ("shutting-down", "stopping", "stopped", "terminated"):
                mark("instance_shutting_down")
            if st == "terminated":
                mark("instance_terminated")
        if all(x in ev for x in ("node_deleted", "web_two_ready_elsewhere", "new_node_ready")) and len(job_back) == len(jobs):
            break
        time.sleep(1.0)
    t_end = time.time() - wall0
    rows = []
    for l in k("logs", "prober", f"--since={int(t_end) + 60}s", check=False).splitlines():
        parts = l.split()
        if len(parts) >= 2:
            rows.append((float(parts[0]) - u0, parts[1] == "ok"))
    probes = [x for x in rows if 0 <= x[0] <= t_end]
    fails = [round(x[0], 2) for x in probes if not x[1]]
    rec = {"mode": mode, "toleration_s": tol, "rep": r, "observed_s": round(t_end, 1), "events_s": ev,
           "probes": len(probes), "probe_failures": len(fails),
           "first_failure_s": fails[0] if fails else None, "last_failure_s": fails[-1] if fails else None,
           "failure_offsets_s": fails,
           "jobs": {j.split("-")[0]: {"step_before": before[j]["step_before"], **job_back.get(j, {"restart_after_s": None})}
                    for j in jobs}}
    if mode == "F":
        st = aws("fis", "get-experiment", "--id", exp)["experiment"]
        rec["fis_state"] = st["state"]["status"]
        aws("fis", "delete-experiment-template", "--id", tpl, check=False)
    note(f"{tag}: {json.dumps({x: rec[x] for x in ('events_s', 'probes', 'probe_failures', 'last_failure_s', 'jobs')})}")
    new = [n for n, v in nodes().items() if v["role"] == "spot" and v["ready"] and n not in before_nodes]
    rec["pull_on_new_node"] = pull_on(new[0], tag) if new else None
    note(f"{tag}: pull {rec['pull_on_new_node']}")
    for j in jobs:
        k("delete", "job", j, "--ignore-not-found", "--wait=false")
    wait(lambda: target not in nodes(), 600, 5)
    rec["target_node_gone_before_next"] = target not in nodes()
    return rec


def main():
    modes = sys.argv[1:] or ["X", "F"]
    account = aws("sts", "get-caller-identity")["Account"]
    role_arn = ensure_fis_role(account) if "F" in modes else None
    path = HERE / "measurement.json"
    out = json.loads(path.read_text(encoding="utf-8")) if path.exists() else {"results": []}
    out.update({"window_s": WINDOW_S, "wait_progress_s": WAIT_PROGRESS_S, "pull_image": PULL_IMAGE,
                "server_version": json.loads(k("version", "-o", "json"))["serverVersion"]["gitVersion"]})
    for mode in modes:
        tol = 30 if mode == "X30" else 300
        for r in range(1, REPS + 1):
            try:
                out["results"].append(reclaim(mode, tol, r, account, role_arn))
            except Exception as e:
                note(f"{mode} {r} failed: {e}")
                out["results"].append({"mode": mode, "toleration_s": tol, "rep": r, "error": scrub(e)[:300]})
            out["log"] = LOG
            path.write_text(json.dumps(out, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
    text = path.read_text(encoding="utf-8")
    assert account not in text and "i-0" not in text and "ip-192" not in text, "private identifiers leaked"


if __name__ == "__main__":
    main()
