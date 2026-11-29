"""Experiment 049 pgvector note: exact search vs HNSW for the word vectors (local Docker, no AWS, no published port).

  <raw>/venv/Scripts/python.exe -I -B pg_probe.py > pg_measurement.json
Reads the baseline vectors that measure.py saved outside the repository. Removes its container and volume at the end.
"""
from pathlib import Path
import json
import subprocess
import sys
import time

import numpy as np

RAW = Path.home() / "Documents" / "cloud-efficiency-raw" / "049"
BASE = "bge-m3_word"
PG_IMAGE = "pgvector/pgvector:pg17"
PG, VOLUME = "lab049-pg", "lab049-pg"
K, EF_SEARCH, WARMUP, MEASURED, SEED = 10, 40, 50, 500, 49
HNSW = (("m16_efc64", 16, 64), ("m16_efc200", 16, 200))
BIG = (100_000, 200_000)
NOISE = 0.02


def sh(args, **kw):
    return subprocess.run(args, check=True, capture_output=True, text=True, encoding="utf-8", **kw).stdout


def psql(sql, timeout=None):
    return subprocess.run(["docker", "exec", "-i", PG, "psql", "-U", "postgres", "-v", "ON_ERROR_STOP=1", "-q", "-At", "-f", "-"],
                          input=sql, check=True, capture_output=True, text=True, encoding="utf-8", timeout=timeout).stdout


def start():
    subprocess.run(["docker", "rm", "-f", PG], capture_output=True)
    subprocess.run(["docker", "volume", "rm", VOLUME], capture_output=True)
    sh(["docker", "run", "-d", "--name", PG, "--memory", "4g", "--cpus", "4", "--shm-size", "2g", "-v", f"{VOLUME}:/var/lib/postgresql/data",
        "-e", "POSTGRES_HOST_AUTH_METHOD=trust", PG_IMAGE, "-c", "shared_buffers=1GB", "-c", "maintenance_work_mem=1500MB",
        "-c", "max_parallel_maintenance_workers=0", "-c", "max_wal_size=8GB"])
    for _ in range(120):
        if subprocess.run(["docker", "exec", PG, "pg_isready", "-U", "postgres"], capture_output=True).returncode == 0:
            time.sleep(2)
            return
        time.sleep(1)
    raise RuntimeError("postgres did not start")


def copy_sql(table, vectors):
    rows = "\n".join(f"{i}\t[{','.join(format(float(x), '.7g') for x in v)}]" for i, v in enumerate(vectors, 1))
    return f"CREATE TABLE {table} (id int PRIMARY KEY, embedding vector({vectors.shape[1]}));\nCOPY {table} FROM STDIN;\n{rows}\n\\.\n"


def topk(table):
    out = psql(f"COPY (SELECT q.id, r.ids FROM queries q, LATERAL (SELECT array_agg(t.id) AS ids FROM (SELECT i.id FROM {table} i "
               f"ORDER BY i.embedding <=> q.embedding LIMIT {K}) t) r ORDER BY q.id) TO STDOUT WITH (DELIMITER '|');")
    return {int(a): [int(x) for x in b.strip("{}").split(",") if x] for a, b in (line.split("|") for line in out.splitlines() if "|" in line)}


def percentiles(v):
    v = sorted(v)
    pick = lambda p: v[min(len(v) - 1, int(round(p * (len(v) - 1))))]
    return {"n": len(v), "p50_ms": round(pick(0.50), 3), "p95_ms": round(pick(0.95), 3), "mean_ms": round(sum(v) / len(v), 3)}


def bench(table, queries, options=""):
    sql = f"\\set qid random(1, {queries})\nSELECT id FROM {table} ORDER BY embedding <=> (SELECT embedding FROM queries WHERE id = :qid) LIMIT {K};\n"
    subprocess.run(["docker", "exec", "-i", PG, "sh", "-c", "cat > /tmp/bench.sql"], input=sql, check=True, capture_output=True, text=True)
    base = ["docker", "exec", "-e", f"PGOPTIONS={options}", PG, "pgbench", "-U", "postgres", "-n", "-f", "/tmp/bench.sql", "-c", "1", "-j", "1", f"--random-seed={SEED}"]
    sh(base + ["-t", str(WARMUP), "postgres"])
    subprocess.run(["docker", "exec", PG, "sh", "-c", "rm -f /tmp/pgb.*"], capture_output=True)
    sh(base + ["-t", str(MEASURED), "-l", "--log-prefix=/tmp/pgb", "postgres"])
    return percentiles([int(line.split()[2]) / 1000 for line in sh(["docker", "exec", PG, "sh", "-c", "cat /tmp/pgb.*"]).splitlines() if line.strip()])


def uses_index(table):
    plan = psql(f"SET hnsw.ef_search = {EF_SEARCH}; EXPLAIN SELECT id FROM {table} ORDER BY embedding <=> (SELECT embedding FROM queries WHERE id = 1) LIMIT {K};")
    return "Index Scan" in plan


def main():
    sys.stdout.reconfigure(encoding="utf-8")
    x = np.load(RAW / "vectors" / f"{BASE}_expr.npy")
    q = np.load(RAW / "vectors" / f"{BASE}_terms.npy")
    res = {"vectors": BASE, "rows": len(x), "queries": len(q), "dim": int(x.shape[1]), "image": PG_IMAGE, "k": K, "ef_search": EF_SEARCH,
           "bench": {"warmup": WARMUP, "measured": MEASURED, "clients": 1}, "docker": sh(["docker", "version", "--format", "{{.Server.Version}}"]).strip()}
    start()
    try:
        psql("CREATE EXTENSION vector;\n" + copy_sql("items", x) + copy_sql("queries", q) + "ANALYZE;")
        res["versions"] = psql("SELECT version(); SELECT extversion FROM pg_extension WHERE extname = 'vector';").strip().splitlines()
        res["table_bytes"] = int(psql("SELECT pg_total_relation_size('items');"))
        truth = topk("items")
        res["exact"] = {"latency": bench("items", len(q)), "uses_index": uses_index("items")}
        res["hnsw"] = {}
        for label, m, efc in HNSW:
            t0 = time.time()
            psql(f"CREATE INDEX idx ON items USING hnsw (embedding vector_cosine_ops) WITH (m = {m}, ef_construction = {efc});")
            build = time.time() - t0
            subprocess.run(["docker", "exec", "-i", PG, "psql", "-U", "postgres", "-q", "-c", f"ALTER DATABASE postgres SET hnsw.ef_search = {EF_SEARCH};"], check=True, capture_output=True)
            got = topk("items")
            res["hnsw"][label] = {"m": m, "ef_construction": efc, "build_s": round(build, 2), "index_bytes": int(psql("SELECT pg_relation_size('idx');")),
                                  "uses_index": uses_index("items"),
                                  "recall_at_10": round(sum(len(set(truth[i]) & set(got[i])) for i in truth) / (K * len(truth)), 4),
                                  "top1_agreement": round(sum(truth[i][0] == (got[i] or [None])[0] for i in truth) / len(truth), 4),
                                  "latency": bench("items", len(q), f"-c hnsw.ef_search={EF_SEARCH}")}
            psql("DROP INDEX idx;")
        res["exact_scaled"] = {}
        for n in BIG:
            copies = -(-n // len(x))
            t0 = time.time()
            psql(f"DROP TABLE IF EXISTS big; SELECT setseed({SEED / 1000}); CREATE TABLE big AS SELECT row_number() OVER ()::int AS id, "
                 f"(i.embedding + (SELECT array_agg((random() - 0.5) * {2 * NOISE}) FROM generate_series(1, {x.shape[1]}) WHERE i.id IS NOT NULL AND c IS NOT NULL)::vector({x.shape[1]})) AS embedding "
                 f"FROM items i, generate_series(1, {copies}) c LIMIT {n}; ANALYZE big;", timeout=1800)
            res["exact_scaled"][str(n)] = {"rows": int(psql("SELECT count(*) FROM big;")), "table_bytes": int(psql("SELECT pg_total_relation_size('big');")),
                                           "generate_s": round(time.time() - t0, 1), "latency": bench("big", len(q))}
    finally:
        subprocess.run(["docker", "rm", "-f", PG], capture_output=True)
        subprocess.run(["docker", "volume", "rm", VOLUME], capture_output=True)
        left = [n for n in sh(["docker", "ps", "-a", "--format", "{{.Names}}"]).split() + sh(["docker", "volume", "ls", "--format", "{{.Name}}"]).split() if n == PG]
        res["cleanup"] = {"left": left}
    print(json.dumps(res, indent=1, ensure_ascii=False))


if __name__ == "__main__":
    main()
