"""Experiment 047 runner: pgvector vs Elasticsearch kNN latency/recall on local Docker (no AWS).

Usage (one engine at a time):
  py -3 -B measure.py pg 50000        # load, exact ground truth, HNSW build, recall, latency, export vectors
  py -3 -B measure.py pg-lowmem 200000
  py -3 -B measure.py es 50000
  py -3 -B measure.py pg 50000 mix    # added dataset variant
  py -3 -B measure.py clean
Raw files (vector exports, ground truth, per-step JSON) go to ~/Documents/cloud-efficiency-raw/047, outside the repository.
Each step writes <raw>/<step>.json; summarize.py merges them into measurement.json.
"""
from pathlib import Path
import http.client
import json
import platform
import random
import subprocess
import sys
import threading
import time

RAW = Path.home() / "Documents" / "cloud-efficiency-raw" / "047"
PG_IMAGE = "pgvector/pgvector:pg17"
ES_IMAGE = "docker.elastic.co/elasticsearch/elasticsearch:8.15.3"
PG, ES, ES_PORT = "lab047-pg", "lab047-es", 59200
DIM, CENTERS, QUERIES, K = 1024, 200, 1000, 10
M, EF_CONSTRUCTION = 16, 64
CANDIDATES = (40, 100, 200)
CLIENTS = (1, 8)
REPEATS, WARMUP, MEASURED = 3, 200, 2000
SEED = 47
INDEX_TIMEOUT_S = 40 * 60
DATASET = "cluster"      # "cluster": centre + noise (pre-registered). "mix": blend of two centres + noise (added, see README design log)


def tag(n):
    return str(n) if DATASET == "cluster" else f"{n}_{DATASET}"


def vector_sql(table, rows):
    """SQL that creates `table` (id, embedding) with `rows` synthetic vectors for the current DATASET."""
    noise = f"(SELECT array_agg((random() - 0.5) * 0.5) FROM generate_series(1, {DIM}) WHERE i IS NOT NULL)::vector({DIM})"
    if DATASET == "cluster":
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


def mem_usage(name):
    return sh(["docker", "stats", "--no-stream", "--format", "{{.MemUsage}}", name]).strip()


def env():
    return {"os": platform.platform(), "python": platform.python_version(), "docker": sh(["docker", "version", "--format", "{{.Server.Version}}"]).strip(),
            "docker_vm": sh(["docker", "info", "--format", "mem={{.MemTotal}} cpus={{.NCPU}}"]).strip(), "cpu": platform.processor()}


def percentiles(values_ms):
    v = sorted(values_ms)
    pick = lambda p: v[min(len(v) - 1, int(round(p * (len(v) - 1))))]
    return {"n": len(v), "p50_ms": round(pick(0.50), 3), "p95_ms": round(pick(0.95), 3), "p99_ms": round(pick(0.99), 3),
            "mean_ms": round(sum(v) / len(v), 3)}


def recall(truth, got):
    return sum(len(set(truth[q]) & set(got.get(q, []))) for q in truth) / (K * len(truth))


def parse_topk(text):
    out = {}
    for line in text.splitlines():
        if "|" in line:
            q, arr = line.split("|", 1)
            out[int(q)] = [int(x) for x in arr.strip("{}").split(",") if x]
    return out


# ---- PostgreSQL / pgvector ----------------------------------------------------
def pg_start(n, memory, shared_buffers):
    subprocess.run(["docker", "rm", "-f", PG], capture_output=True)
    sh(["docker", "run", "-d", "--name", PG, "--memory", memory, "--cpus", "4", "--shm-size", "2g", "-v", f"lab047-pg-{tag(n)}:/var/lib/postgresql/data",
        "-e", "POSTGRES_HOST_AUTH_METHOD=trust", PG_IMAGE, "-c", f"shared_buffers={shared_buffers}", "-c", "maintenance_work_mem=1500MB",
        "-c", "max_parallel_maintenance_workers=3", "-c", "max_wal_size=8GB"])
    for _ in range(120):
        r = subprocess.run(["docker", "exec", PG, "pg_isready", "-U", "postgres"], capture_output=True)
        if r.returncode == 0:
            time.sleep(2)
            return
        time.sleep(1)
    raise RuntimeError("postgres did not start")


TOPK_SQL = "COPY (SELECT q.id, ARRAY(SELECT i.id FROM items i ORDER BY i.embedding <=> q.embedding LIMIT {k}) FROM queries q ORDER BY q.id) TO STDOUT WITH (DELIMITER '|');"
BENCH_SQL = "\\set qid random(1, {q})\nSELECT id FROM items ORDER BY embedding <=> (SELECT embedding FROM queries WHERE id = :qid) LIMIT {k};\n"


def pg_bench(ef, clients):
    opts = f"-c hnsw.ef_search={ef}"
    base = ["docker", "exec", "-e", f"PGOPTIONS={opts}", PG, "pgbench", "-U", "postgres", "-n", "-f", "/tmp/bench.sql", "-c", str(clients), "-j", str(clients),
            f"--random-seed={SEED}"]
    sh(base + ["-t", str(WARMUP // clients), "postgres"])
    runs = []
    for _ in range(REPEATS):
        subprocess.run(["docker", "exec", PG, "sh", "-c", "rm -f /tmp/pgb.*"], capture_output=True)
        t0 = time.time()
        sh(base + ["-t", str(MEASURED // clients), "-l", "--log-prefix=/tmp/pgb", "postgres"])
        wall = time.time() - t0
        log = sh(["docker", "exec", PG, "sh", "-c", "cat /tmp/pgb.*"])
        lat = [int(line.split()[2]) / 1000 for line in log.splitlines() if line.strip()]
        runs.append({**percentiles(lat), "qps": round(len(lat) / wall, 1)})
    return runs


def pg_latency(label):
    sub = BENCH_SQL.format(q=QUERIES, k=K)
    subprocess.run(["docker", "exec", "-i", PG, "sh", "-c", "cat > /tmp/bench.sql"], input=sub, text=True, check=True)
    plan = psql(f"EXPLAIN SELECT id FROM items ORDER BY embedding <=> (SELECT embedding FROM queries WHERE id = 1) LIMIT {K};")
    out = {"plan_uses_hnsw": "items_embedding_idx" in plan or "hnsw" in plan.lower(), "runs": {}}
    for ef in CANDIDATES:
        for c in CLIENTS:
            out["runs"][f"{ef}|{c}"] = pg_bench(ef, c)
            print(label, "ef", ef, "clients", c, out["runs"][f"{ef}|{c}"], flush=True)
    out["container_memory"] = mem_usage(PG)
    return out


def step_pg(n):
    RAW.mkdir(parents=True, exist_ok=True)
    subprocess.run(["docker", "rm", "-f", PG], capture_output=True)
    subprocess.run(["docker", "volume", "rm", f"lab047-pg-{tag(n)}"], capture_output=True)
    pg_start(n, "4g", "1GB")
    res = {"engine": "pgvector", "dataset": DATASET, "vectors": n, "memory": "4g", "env": env(), "image": PG_IMAGE,
           "versions": {}, "timings_s": {}, "sizes_bytes": {}, "recall": {}}
    t = time.time()
    psql(f"""
CREATE EXTENSION vector;
SELECT setseed({SEED / 1000});
CREATE TABLE centers AS SELECT c AS id, (SELECT array_agg(random() * 2 - 1) FROM generate_series(1, {DIM}) WHERE c IS NOT NULL)::vector({DIM}) AS v
  FROM generate_series(0, {CENTERS - 1}) c;
{vector_sql("items", n)}
{vector_sql("queries", QUERIES)}
ALTER TABLE queries ADD PRIMARY KEY (id);
ANALYZE;
""")
    res["timings_s"]["generate"] = round(time.time() - t, 1)
    v = psql("SHOW server_version; SELECT extversion FROM pg_extension WHERE extname = 'vector';").splitlines()
    res["versions"] = {"postgres": v[0].split()[0], "pgvector": v[1].strip()}
    print("generated", res["timings_s"], res["versions"], flush=True)
    t = time.time()
    truth_text = psql(TOPK_SQL.format(k=K))
    res["timings_s"]["exact_topk_all_queries"] = round(time.time() - t, 1)
    (RAW / f"truth_{tag(n)}.txt").write_text(truth_text, encoding="utf-8")
    truth = parse_topk(truth_text)
    print("exact", res["timings_s"], flush=True)
    t = time.time()
    psql(f"CREATE INDEX items_embedding_idx ON items USING hnsw (embedding vector_cosine_ops) WITH (m = {M}, ef_construction = {EF_CONSTRUCTION});",
         timeout=INDEX_TIMEOUT_S)
    res["timings_s"]["index_build"] = round(time.time() - t, 1)
    sizes = psql("SELECT pg_total_relation_size('items') - pg_indexes_size('items'), pg_relation_size('items_embedding_idx');").strip().split("|")
    res["sizes_bytes"] = {"table_with_toast": int(sizes[0]), "hnsw_index": int(sizes[1])}
    print("index", res["timings_s"], res["sizes_bytes"], flush=True)
    for ef in CANDIDATES:
        got = parse_topk(psql(f"SET hnsw.ef_search = {ef};\n" + TOPK_SQL.format(k=K)))
        res["recall"][str(ef)] = round(recall(truth, got), 4)
    print("recall", res["recall"], flush=True)
    res["latency"] = pg_latency(f"pg {n}")
    for name in ("items", "queries"):
        with (RAW / f"{name}_{tag(n)}.tsv").open("w", encoding="utf-8", newline="\n") as f:
            subprocess.run(["docker", "exec", PG, "psql", "-U", "postgres", "-q", "-At", "-c",
                            f"COPY (SELECT id, embedding FROM {name} ORDER BY id) TO STDOUT;"], stdout=f, check=True)
    subprocess.run(["docker", "rm", "-f", PG], capture_output=True)
    (RAW / f"pg_{tag(n)}.json").write_text(json.dumps(res, indent=1), encoding="utf-8")


def step_pg_lowmem(n):
    pg_start(n, "1g", "256MB")
    res = {"engine": "pgvector", "dataset": DATASET, "vectors": n, "memory": "1g", "env": env(), "image": PG_IMAGE}
    res["latency"] = pg_latency(f"pg-lowmem {n}")
    subprocess.run(["docker", "rm", "-f", PG], capture_output=True)
    (RAW / f"pg_lowmem_{tag(n)}.json").write_text(json.dumps(res, indent=1), encoding="utf-8")


# ---- Elasticsearch ------------------------------------------------------------
def es(method, path, body=None, timeout=600):
    conn = http.client.HTTPConnection("127.0.0.1", ES_PORT, timeout=timeout)
    data = body if isinstance(body, (bytes, type(None))) else json.dumps(body).encode()
    conn.request(method, path, body=data, headers={"Content-Type": "application/x-ndjson" if path.endswith("_bulk") else "application/json"})
    r = conn.getresponse()
    out = r.read()
    conn.close()
    if r.status >= 300:
        raise RuntimeError(f"{method} {path} -> {r.status} {out[:300]!r}")
    return json.loads(out)


def es_bench(bodies, clients, rng):
    order = [rng.randrange(len(bodies)) for _ in range(WARMUP + MEASURED)]

    def worker(ids, sink):
        conn = http.client.HTTPConnection("127.0.0.1", ES_PORT, timeout=120)
        for i in ids:
            t0 = time.perf_counter()
            conn.request("POST", "/items/_search", body=bodies[i], headers={"Content-Type": "application/json"})
            took = json.loads(conn.getresponse().read())["took"]
            sink.append(((time.perf_counter() - t0) * 1000, took))
        conn.close()

    def run(ids):
        sinks = [[] for _ in range(clients)]
        threads = [threading.Thread(target=worker, args=(ids[c::clients], sinks[c])) for c in range(clients)]
        t0 = time.time()
        [t.start() for t in threads]
        [t.join() for t in threads]
        return [x for s in sinks for x in s], time.time() - t0

    run(order[:WARMUP])
    runs = []
    for _ in range(REPEATS):
        lat, wall = run(order[WARMUP:])
        runs.append({**percentiles([a for a, _ in lat]), "took_p50_ms": percentiles([b for _, b in lat])["p50_ms"],
                     "took_p95_ms": percentiles([b for _, b in lat])["p95_ms"], "qps": round(len(lat) / wall, 1)})
    return runs


def step_es(n):
    subprocess.run(["docker", "rm", "-f", ES], capture_output=True)
    sh(["docker", "run", "-d", "--name", ES, "--memory", "4g", "--cpus", "4", "-p", f"127.0.0.1:{ES_PORT}:9200", "-e", "discovery.type=single-node",
        "-e", "xpack.security.enabled=false", "-e", "ES_JAVA_OPTS=-Xms2g -Xmx2g", ES_IMAGE])
    for _ in range(180):
        try:
            info = es("GET", "/")
            break
        except Exception:
            time.sleep(2)
    else:
        raise RuntimeError("elasticsearch did not start")
    res = {"engine": "elasticsearch", "dataset": DATASET, "vectors": n, "memory": "4g", "heap": "2g", "env": env(), "image": ES_IMAGE,
           "versions": {"elasticsearch": info["version"]["number"], "lucene": info["version"]["lucene_version"]}, "timings_s": {}, "sizes_bytes": {}, "recall": {}}
    es("PUT", "/items", {"settings": {"number_of_shards": 1, "number_of_replicas": 0, "refresh_interval": "-1"},
                         "mappings": {"_source": {"excludes": ["embedding"]}, "properties": {"embedding": {
                             "type": "dense_vector", "dims": DIM, "index": True, "similarity": "cosine",
                             "index_options": {"type": "hnsw", "m": M, "ef_construction": EF_CONSTRUCTION}}}}})
    t = time.time()
    batch, count = [], 0
    with (RAW / f"items_{tag(n)}.tsv").open(encoding="utf-8") as f:
        for line in f:
            i, vec = line.rstrip("\n").split("\t")
            batch.append(f'{{"index":{{"_id":"{i}"}}}}\n{{"embedding":{vec}}}\n')
            if len(batch) == 500:
                r = es("POST", "/items/_bulk", "".join(batch).encode())
                assert not r["errors"], r
                count += len(batch)
                batch = []
        if batch:
            r = es("POST", "/items/_bulk", "".join(batch).encode())
            assert not r["errors"], r
            count += len(batch)
    res["timings_s"]["bulk_load"] = round(time.time() - t, 1)
    t = time.time()
    es("POST", "/items/_refresh")
    es("POST", "/items/_forcemerge?max_num_segments=1", timeout=INDEX_TIMEOUT_S)
    es("POST", "/items/_refresh")
    res["timings_s"]["forcemerge_to_one_segment"] = round(time.time() - t, 1)
    stats = es("GET", "/items/_stats/store,docs,segments")["_all"]["primaries"]
    res["sizes_bytes"] = {"store": stats["store"]["size_in_bytes"]}
    res["docs"], res["segments"] = stats["docs"]["count"], stats["segments"]["count"]
    assert res["docs"] == n == count, (res["docs"], n, count)
    print("loaded", res["timings_s"], res["sizes_bytes"], res["segments"], flush=True)
    queries = {}
    with (RAW / f"queries_{tag(n)}.tsv").open(encoding="utf-8") as f:
        for line in f:
            i, vec = line.rstrip("\n").split("\t")
            queries[int(i)] = vec
    truth = parse_topk((RAW / f"truth_{tag(n)}.txt").read_text(encoding="utf-8"))
    body = lambda vec, nc: f'{{"knn":{{"field":"embedding","query_vector":{vec},"k":{K},"num_candidates":{nc}}},"size":{K},"_source":false}}'.encode()
    res["latency"] = {"runs": {}}
    for nc in CANDIDATES:
        got = {q: [int(h["_id"]) for h in es("POST", "/items/_search", body(v, nc))["hits"]["hits"]] for q, v in queries.items()}
        res["recall"][str(nc)] = round(recall(truth, got), 4)
        bodies = [body(queries[q], nc) for q in sorted(queries)]
        for c in CLIENTS:
            res["latency"]["runs"][f"{nc}|{c}"] = es_bench(bodies, c, random.Random(SEED))
            print("es", n, "num_candidates", nc, "clients", c, res["recall"][str(nc)], res["latency"]["runs"][f"{nc}|{c}"], flush=True)
    res["latency"]["container_memory"] = mem_usage(ES)
    subprocess.run(["docker", "rm", "-f", "-v", ES], capture_output=True)
    (RAW / f"es_{tag(n)}.json").write_text(json.dumps(res, indent=1), encoding="utf-8")


def clean():
    for name in (PG, ES):
        subprocess.run(["docker", "rm", "-f", "-v", name], capture_output=True)
    vols = [v for v in sh(["docker", "volume", "ls", "-q"]).split() if v.startswith("lab047-")]
    for v in vols:
        subprocess.run(["docker", "volume", "rm", v], capture_output=True)
    left = [x for x in sh(["docker", "ps", "-a", "--format", "{{.Names}}"]).split() if x.startswith("lab047")]
    left += [v for v in sh(["docker", "volume", "ls", "-q"]).split() if v.startswith("lab047-")]
    print(json.dumps({"removed_volumes": vols, "left": left}))
    return {"removed_volumes": vols, "left": left}


if __name__ == "__main__":
    cmd = sys.argv[1]
    if len(sys.argv) > 3:
        DATASET = sys.argv[3]
    if cmd == "clean":
        (RAW / "cleanup.json").write_text(json.dumps(clean()), encoding="utf-8")
    else:
        {"pg": step_pg, "pg-lowmem": step_pg_lowmem, "es": step_es}[cmd](int(sys.argv[2]))
