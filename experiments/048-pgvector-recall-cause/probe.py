"""Experiment 048 runner: why did pgvector HNSW recall stay low in experiment 047? (local Docker, no AWS)

Usage:
  py -3 -B probe.py run 50000 cluster   # generate (same SQL and seed as 047), exact top-10, then every index configuration
  py -3 -B probe.py run 50000 mix
  py -3 -B probe.py clean
Raw per-step JSON goes to ~/Documents/cloud-efficiency-raw/048, outside the repository. summarize.py merges it into measurement.json.
"""
from pathlib import Path
import json
import platform
import subprocess
import sys
import time

RAW = Path.home() / "Documents" / "cloud-efficiency-raw" / "048"
RAW_047 = RAW.parent / "047"
PG_IMAGE = "pgvector/pgvector:pg17"
PG, VOLUME = "lab048-pg", "lab048-pg"
DIM, CENTERS, QUERIES, K = 1024, 200, 1000, 10
EF_SEARCH = (40, 100, 200, 400, 1000)
REPEATS, WARMUP, MEASURED = 3, 200, 2000
SEED = 47
INDEX_TIMEOUT_S = 20 * 60
# (label, m, ef_construction, parallel maintenance workers). "base" repeats the 047 build; everything after "serial" is built serially.
CONFIGS = {
    "cluster": (("base", 16, 64, 3), ("serial", 16, 64, 0), ("efc200", 16, 200, 0), ("efc400", 16, 400, 0),
                ("m32", 32, 64, 0), ("m32_efc200", 32, 200, 0), ("m64_efc200", 64, 200, 0)),
    "mix": (("serial", 16, 64, 0), ("m32_efc200", 32, 200, 0)),
}


def vector_sql(table, rows, dataset):
    """Same generator as experiment 047 (measure.py), so the same seed gives the same vectors."""
    noise = f"(SELECT array_agg((random() - 0.5) * 0.5) FROM generate_series(1, {DIM}) WHERE i IS NOT NULL)::vector({DIM})"
    if dataset == "cluster":
        return (f"CREATE TABLE {table} AS SELECT i AS id, (c.v + {noise})::vector({DIM}) AS embedding "
                f"FROM generate_series(1, {rows}) i JOIN centers c ON c.id = i % {CENTERS};")
    fill = lambda x: f"array_fill(({x})::real, ARRAY[{DIM}])::vector({DIM})"
    return (f"CREATE TABLE {table} AS SELECT i AS id, (c1.v * {fill('w.a')} + c2.v * {fill('1 - w.a')} + {noise})::vector({DIM}) AS embedding "
            f"FROM generate_series(1, {rows}) i JOIN centers c1 ON c1.id = i % {CENTERS} JOIN centers c2 ON c2.id = (i / 7) % {CENTERS}, "
            f"LATERAL (SELECT random() AS a WHERE i IS NOT NULL) w;")


def sh(args, **kw):
    return subprocess.run(args, check=True, capture_output=True, text=True, encoding="utf-8", **kw).stdout


def psql(sql, timeout=None):
    return subprocess.run(["docker", "exec", "-i", PG, "psql", "-U", "postgres", "-v", "ON_ERROR_STOP=1", "-q", "-At", "-f", "-"],
                          input=sql, check=True, capture_output=True, text=True, encoding="utf-8", timeout=timeout).stdout


def env():
    return {"os": platform.platform(), "python": platform.python_version(), "docker": sh(["docker", "version", "--format", "{{.Server.Version}}"]).strip(),
            "docker_vm": sh(["docker", "info", "--format", "mem={{.MemTotal}} cpus={{.NCPU}}"]).strip()}


def percentiles(values_ms):
    v = sorted(values_ms)
    pick = lambda p: v[min(len(v) - 1, int(round(p * (len(v) - 1))))]
    return {"n": len(v), "p50_ms": round(pick(0.50), 3), "p95_ms": round(pick(0.95), 3), "p99_ms": round(pick(0.99), 3),
            "mean_ms": round(sum(v) / len(v), 3)}


TOPK_SQL = ("COPY (SELECT q.id, r.ids, r.ds FROM queries q, LATERAL (SELECT array_agg(t.id) AS ids, array_agg(t.d) AS ds FROM "
            "(SELECT i.id, i.embedding <=> q.embedding AS d FROM items i ORDER BY i.embedding <=> q.embedding LIMIT {k}) t) r ORDER BY q.id) "
            "TO STDOUT WITH (DELIMITER '|');")
BENCH_SQL = "\\set qid random(1, {q})\nSELECT id FROM items ORDER BY embedding <=> (SELECT embedding FROM queries WHERE id = :qid) LIMIT {k};\n"


def parse_results(text):
    """'qid|{ids}|{distances}' lines -> {qid: (ids, distances)}."""
    out = {}
    for line in text.splitlines():
        if "|" in line:
            q, ids, ds = line.split("|")
            out[int(q)] = ([int(x) for x in ids.strip("{}").split(",") if x], [float(x) for x in ds.strip("{}").split(",") if x])
    return out


def compare(truth, got, centers=CENTERS):
    """Per-query overlap histogram plus where the misses went. The cluster of id x is x % centers for both items and queries."""
    hist = [0] * (K + 1)
    wrong_cluster_queries = wrong_cluster_results = short = 0
    rel_err = []
    for q, (t_ids, t_ds) in truth.items():
        g_ids, g_ds = got.get(q, ([], []))
        hist[len(set(t_ids) & set(g_ids))] += 1
        outside = sum(1 for x in g_ids if x % centers != q % centers)
        wrong_cluster_results += outside
        wrong_cluster_queries += 1 if g_ids and outside == len(g_ids) else 0
        short += 1 if len(g_ids) < K else 0
        if g_ds and t_ds:
            rel_err.append(max(g_ds) / max(t_ds) - 1)
    rel_err.sort()
    return {"overlap_hist": hist, "queries_all_results_in_other_cluster": wrong_cluster_queries, "results_in_other_cluster": wrong_cluster_results,
            "queries_with_fewer_than_k_results": short,
            "kth_distance_rel_error_median": round(rel_err[len(rel_err) // 2], 6), "kth_distance_rel_error_p95": round(rel_err[int(0.95 * (len(rel_err) - 1))], 6)}


def pg_start():
    subprocess.run(["docker", "rm", "-f", PG], capture_output=True)
    subprocess.run(["docker", "volume", "rm", VOLUME], capture_output=True)
    sh(["docker", "run", "-d", "--name", PG, "--memory", "4g", "--cpus", "4", "--shm-size", "2g", "-v", f"{VOLUME}:/var/lib/postgresql/data",
        "-e", "POSTGRES_HOST_AUTH_METHOD=trust", PG_IMAGE, "-c", "shared_buffers=1GB", "-c", "maintenance_work_mem=1500MB",
        "-c", "max_parallel_maintenance_workers=3", "-c", "max_wal_size=8GB"])
    for _ in range(120):
        if subprocess.run(["docker", "exec", PG, "pg_isready", "-U", "postgres"], capture_output=True).returncode == 0:
            time.sleep(2)
            return
        time.sleep(1)
    raise RuntimeError("postgres did not start")


def bench(ef):
    base = ["docker", "exec", "-e", f"PGOPTIONS=-c hnsw.ef_search={ef}", PG, "pgbench", "-U", "postgres", "-n", "-f", "/tmp/bench.sql", "-c", "1", "-j", "1",
            f"--random-seed={SEED}"]
    sh(base + ["-t", str(WARMUP), "postgres"])
    runs = []
    for _ in range(REPEATS):
        subprocess.run(["docker", "exec", PG, "sh", "-c", "rm -f /tmp/pgb.*"], capture_output=True)
        t0 = time.time()
        sh(base + ["-t", str(MEASURED), "-l", "--log-prefix=/tmp/pgb", "postgres"])
        wall = time.time() - t0
        lat = [int(line.split()[2]) / 1000 for line in sh(["docker", "exec", PG, "sh", "-c", "cat /tmp/pgb.*"]).splitlines() if line.strip()]
        runs.append({**percentiles(lat), "qps": round(len(lat) / wall, 1)})
    return runs


def run(n, dataset):
    RAW.mkdir(parents=True, exist_ok=True)
    pg_start()
    res = {"dataset": dataset, "vectors": n, "env": env(), "image": PG_IMAGE, "timings_s": {}, "configs": {}}
    t = time.time()
    psql(f"""
CREATE EXTENSION vector;
SELECT setseed({SEED / 1000});
CREATE TABLE centers AS SELECT c AS id, (SELECT array_agg(random() * 2 - 1) FROM generate_series(1, {DIM}) WHERE c IS NOT NULL)::vector({DIM}) AS v
  FROM generate_series(0, {CENTERS - 1}) c;
{vector_sql("items", n, dataset)}
{vector_sql("queries", QUERIES, dataset)}
ALTER TABLE queries ADD PRIMARY KEY (id);
ANALYZE;
""")
    res["timings_s"]["generate"] = round(time.time() - t, 1)
    v = psql("SHOW server_version; SELECT extversion FROM pg_extension WHERE extname = 'vector';").splitlines()
    res["versions"] = {"postgres": v[0].split()[0], "pgvector": v[1].strip()}
    t = time.time()
    truth = parse_results(psql(TOPK_SQL.format(k=K)))
    res["timings_s"]["exact_topk_all_queries"] = round(time.time() - t, 1)
    # Same data as 047? Compare against the ground truth saved by 047 (if that raw file is still there).
    old = RAW_047 / f"truth_{n if dataset == 'cluster' else f'{n}_{dataset}'}.txt"
    if old.exists():
        prev = {int(a): set(int(x) for x in b.strip("{}").split(",") if x) for a, b in (l.split("|", 1) for l in old.read_text(encoding="utf-8").splitlines() if "|" in l)}
        res["same_truth_as_047"] = sum(1 for q in truth if set(truth[q][0]) == prev.get(q)) / len(truth)
    res["truth"] = {"queries": len(truth),
                    "queries_with_all_true_neighbours_in_own_cluster": sum(1 for q, (ids, _) in truth.items() if all(x % CENTERS == q % CENTERS for x in ids)),
                    "kth_distance_median": round(sorted(max(ds) for _, ds in truth.values())[len(truth) // 2], 6)}
    print("generated", res["timings_s"], res["versions"], res.get("same_truth_as_047"), res["truth"], flush=True)
    subprocess.run(["docker", "exec", "-i", PG, "sh", "-c", "cat > /tmp/bench.sql"], input=BENCH_SQL.format(q=QUERIES, k=K), text=True, check=True)
    for label, m, efc, workers in CONFIGS[dataset]:
        c = {"m": m, "ef_construction": efc, "parallel_workers": workers, "search": {}}
        t = time.time()
        try:
            psql(f"SET max_parallel_maintenance_workers = {workers};\n"
                 f"CREATE INDEX items_embedding_idx ON items USING hnsw (embedding vector_cosine_ops) WITH (m = {m}, ef_construction = {efc});",
                 timeout=INDEX_TIMEOUT_S)
        except subprocess.TimeoutExpired:
            c["status"] = "incomplete: index build exceeded 20 minutes"
            res["configs"][label] = c
            subprocess.run(["docker", "restart", PG], capture_output=True)
            time.sleep(10)
            psql("DROP INDEX IF EXISTS items_embedding_idx;")
            continue
        c["index_build_s"] = round(time.time() - t, 1)
        c["index_bytes"] = int(psql("SELECT pg_relation_size('items_embedding_idx');").strip())
        plan = psql(f"SET enable_seqscan = on; EXPLAIN SELECT q.id, r.ids FROM queries q, LATERAL (SELECT array_agg(t.id) AS ids FROM "
                    f"(SELECT i.id FROM items i ORDER BY i.embedding <=> q.embedding LIMIT {K}) t) r;")
        c["plan_uses_hnsw"] = "items_embedding_idx" in plan
        for ef in EF_SEARCH:
            c["search"][str(ef)] = compare(truth, parse_results(psql(f"SET hnsw.ef_search = {ef};\n" + TOPK_SQL.format(k=K))))
        c["latency_ef40_1client"] = bench(40)
        psql("DROP INDEX items_embedding_idx;")
        res["configs"][label] = c
        print(dataset, label, c["index_build_s"], c["index_bytes"], c["plan_uses_hnsw"],
              {ef: s["overlap_hist"] for ef, s in c["search"].items()}, c["latency_ef40_1client"][1]["p95_ms"], flush=True)
        (RAW / f"run_{dataset}_{n}.json").write_text(json.dumps(res, indent=1), encoding="utf-8")
    subprocess.run(["docker", "rm", "-f", PG], capture_output=True)
    subprocess.run(["docker", "volume", "rm", VOLUME], capture_output=True)
    (RAW / f"run_{dataset}_{n}.json").write_text(json.dumps(res, indent=1), encoding="utf-8")


def clean():
    subprocess.run(["docker", "rm", "-f", "-v", PG], capture_output=True)
    subprocess.run(["docker", "volume", "rm", VOLUME], capture_output=True)
    left = [x for x in sh(["docker", "ps", "-a", "--format", "{{.Names}}"]).split() if x.startswith("lab048")]
    left += [v for v in sh(["docker", "volume", "ls", "-q"]).split() if v.startswith("lab048")]
    return {"left": left}


if __name__ == "__main__":
    if sys.argv[1] == "clean":
        RAW.mkdir(parents=True, exist_ok=True)
        out = clean()
        (RAW / "cleanup.json").write_text(json.dumps(out), encoding="utf-8")
        print(json.dumps(out))
    else:
        run(int(sys.argv[2]), sys.argv[3])
