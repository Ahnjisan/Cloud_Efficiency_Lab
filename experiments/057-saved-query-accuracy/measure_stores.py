"""Experiment 057, stage 3: measure S0-S6 on local Docker. No LLM call. About 10 minutes; prints progress to stderr.

  python -B measure_stores.py <folder that holds Rec> <bolt url of the corrected graph> [part ...] > stores.json

Starts lab057-valkey (S1, S4, S5), lab057-valkey-aof (S2) and lab057-postgres (S3, S4, S6), 1 CPU and 512 MiB each, on 127.0.0.1 only,
and removes these containers and their volumes at the end.
"""
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from statistics import median
import json
import random
import sys
import threading
import time

import score
import stores
from stores import Postgres, Store, Tiered, Valkey, docker, methods, wait_ready

SEED, ROUNDS, PER_DAY, DAYS = 57, 5, 50, 7
SHARES = (0.10, 0.0, 0.30, 0.50)
BOX = {"lab057-valkey": (57679, 6379, "valkey/valkey:8", [], ["valkey-server", "--save", "", "--appendonly", "no"], Valkey),
       "lab057-valkey-aof": (57680, 6379, "valkey/valkey:8", [], ["valkey-server", "--save", "", "--appendonly", "yes", "--appendfsync", "everysec"], Valkey),
       "lab057-postgres": (57632, 5432, "postgres:16", ["-e", "POSTGRES_HOST_AUTH_METHOD=trust"], [], Postgres)}
USES = {"S1": ["lab057-valkey"], "S2": ["lab057-valkey-aof"], "S3": ["lab057-postgres"], "S4": ["lab057-valkey", "lab057-postgres"],
        "S5": ["lab057-valkey"], "S6": ["lab057-postgres"]}


def say(*a):
    print(time.strftime("%H:%M:%S"), *a, file=sys.stderr, flush=True)


def start():
    for name, (port, inner, image, env, args, kind) in BOX.items():
        docker("run", "-d", "--name", name, "--cpus", "1", "--memory", "512m", "-p", f"127.0.0.1:{port}:{inner}", *env, image, *args)
    for name, (port, *_, kind) in BOX.items():
        wait_ready(kind, port)
    time.sleep(3)                                                    # PostgreSQL restarts once after initdb
    for name, (port, *_, kind) in BOX.items():
        wait_ready(kind, port)


def stop():
    for name in BOX:
        try:
            docker("rm", "-f", "-v", name)
        except RuntimeError as e:
            say(e)


def new_stores():
    return [Store(kind, port) for port, *_, kind in (BOX[n] for n in ("lab057-valkey", "lab057-valkey-aof", "lab057-postgres"))]


def fresh_methods(**options):
    cache, durable, table = new_stores()
    for s in (cache, durable, table):
        s.clear()
    return methods(cache, durable, table, **options)


def percentile(values, q):
    v = sorted(values)
    return v[min(len(v) - 1, int(q * len(v)))]


def times(values):
    return {"n": len(values), "median_ms": 1000 * median(values), "p95_ms": 1000 * percentile(values, .95), "p99_ms": 1000 * percentile(values, .99)}


class Neo:
    def __init__(self, url):
        import neo4j
        self.neo4j, self.driver = neo4j, neo4j.GraphDatabase.driver(url, notifications_min_severity="OFF")
        self("RETURN 'x' AS item_id", {})

    def __call__(self, query, params):
        try:
            with self.driver.session(default_access_mode="READ") as s:
                rows = s.run(self.neo4j.Query(query, timeout=20), params).data()
        except self.neo4j.exceptions.Neo4jError:
            return None
        return None if any(r.get("item_id") is None for r in rows) else sorted({r["item_id"] for r in rows})

    def forget_plans(self):
        with self.driver.session() as s:
            s.run("CALL db.clearQueryCaches()").consume()


def requests(folder):
    """The stage 1 conditions, each with one of its three generated queries (fixed seed) and the recorded calls."""
    rows, rng, out = score.G.saved_rows("main"), random.Random(SEED), []
    price = {**score.G.llm.PRICE, "cache_creation_input_tokens": 0.10, "cache_read_input_tokens": 0.10}       # the PoC does not mark a cache
    for x in score.collect(folder):
        i = rng.randrange(len(x["queries"]))
        calls = {}
        for name, tag in (("normalize", "normalize"), ("key", "key"), ("query", f"query{i + 1}")):
            r = rows.get(f"{x['c']['id']}/{tag}")
            if r:
                calls[name] = {"seconds": r["seconds"], "usd": r["usd"], "usd_plain": sum(r["usage"][k] * p for k, p in price.items()) / 1e6}
        out.append({"spec": x["spec"], "c": x["c"], "normal": x["normal"], "key": x["key"], "query": x["queries"][i][0], "calls": calls})
    return out


def trace(pool, share):
    """Days of requests. New ones are drawn without replacement; a repeat is any earlier request of the trace."""
    rng = random.Random(f"{SEED}/{share}")
    fresh, seen, days = rng.sample(pool, len(pool)), [], []
    for _ in range(DAYS):
        day = []
        for _ in range(PER_DAY):
            r = rng.choice(seen) if seen and rng.random() < share else fresh.pop()
            day.append(r)
            seen.append(r)
        days.append(day)
    return days


def part_replay(pool, neo):
    out = {}
    for share in SHARES:
        days, rows = trace(pool, share), {}
        for round_ in range(ROUNDS):
            order = list(methods(None, None, None))
            random.Random(f"{SEED}/{share}/{round_}").shuffle(order)
            for name in order:
                m = fresh_methods()[name]
                neo.forget_plans()
                got = []
                for i, day in enumerate(days):
                    if i:
                        m.new_day()
                    got += [m.handle(r, neo) for r in day]
                rows.setdefault(name, []).append((got, m.changed, m.stale))
        answers = [r["c"]["answer"] for day in days for r in day]
        out[str(share)] = {name: replay_summary(runs, answers) for name, runs in rows.items()}
        say("replay", share, {n: round(r["total_s"]["median"][0], 2) for n, r in out[str(share)].items()})
    return out


def replay_summary(runs, answers):
    total = [[r["llm"] + r["store"] + r["neo"] for r in got] for got, *_ in runs]
    first = runs[0][0]
    split = lambda part, keep: times([r[part] for got, *_ in runs for r in got if keep(r)] or [0])
    saved = lambda r: r["from"] != "new"
    group = lambda keep: {"requests": sum(map(keep, first)), "llm": split("llm", keep), "store": split("store", keep), "neo": split("neo", keep),
                          "total": times([r["llm"] + r["store"] + r["neo"] for got, *_ in runs for r in got if keep(r)] or [0])}
    return {"requests": len(first), "from": dict(Counter(r["from"] for r in first)), "calls": {k: sum(r["calls"][k] for r in first) for k in first[0]["calls"]},
            "usd": sum(r["usd"] for r in first), "usd_cached": sum(r["usd_cached"] for r in first),
            "total_s": {"median": [median(t) for t in total], "p95": [percentile(t, .95) for t in total], "mean": [sum(t) / len(t) for t in total]},
            "found": group(saved), "not_found": group(lambda r: not saved(r)), "exact": sum(r["items"] == sorted(a) for r, a in zip(first, answers)) / len(first),
            "same_items_every_round": all([r["items"] for r in got] == [r["items"] for r in first] for got, *_ in runs),
            "changed_content": sum(c for _, c, _ in runs), "stale": sum(s for *_, s in runs)}


def entry(pool, i):
    r = [x for x in pool if x["query"]][i % sum(bool(x["query"]) for x in pool)]
    return json.dumps({"schema": "v1", "query": r["query"][0], "params": r["query"][1], "numbers": [[1.0, "V"]]}, ensure_ascii=False)


def part_lookup(pool, neo):
    entries = [entry(pool, i) for i in range(500)]
    cells = {}
    for size in (100, 1000, 10000):
        cache, durable, table = new_stores()
        for s in (cache, durable, table):
            s.clear()
            with ThreadPoolExecutor(8) as ex:
                list(ex.map(lambda i: s.set(f"key|v1|{i}", entries[i % 500]), range(size)))
        docker("exec", "lab057-postgres", "psql", "-U", "postgres", "-c", "VACUUM ANALYZE saved_query")
        ways = {"valkey": cache, "valkey_disk": durable, "postgres": table, "valkey_then_postgres": Tiered(cache, table)}
        for round_ in range(ROUNDS):
            jobs = [(w, n) for w in ways for n in (1, 10, 50)]
            random.Random(f"{SEED}/{size}/{round_}").shuffle(jobs)
            for way, clients in jobs:
                each, bar, found = 1000 // clients if clients < 50 else 40, threading.Barrier(clients), []

                def client(c):
                    rng, mine = random.Random(f"{round_}/{c}"), []
                    keys = [f"key|v1|{rng.randrange(size)}" for _ in range(each + 5)]
                    for k in keys[:5]:
                        ways[way].get(k)                                # connects and warms up
                    bar.wait()
                    for k in keys[5:]:
                        t = time.perf_counter()
                        v = ways[way].get(k)
                        mine.append(time.perf_counter() - t)
                        assert v == entries[int(k.split("|")[2]) % 500]
                    return mine

                with ThreadPoolExecutor(clients) as ex:
                    for mine in ex.map(client, range(clients)):
                        found += mine
                cells.setdefault((way, size, clients), []).extend(found)
        say("lookup", size)
    return [{"store": w, "keys": s, "clients": c, **times(v)} for (w, s, c), v in cells.items()]


def used_memory(c):
    return int(next(l.split(":")[1] for l in c.command("INFO", "memory").decode().splitlines() if l.startswith("used_memory:")))


def part_space(pool, neo):
    entries, out = [entry(pool, i) for i in range(500)], {"entry_bytes_mean": sum(len(entry(pool, i).encode()) for i in range(500)) / 500}
    for size in (100, 1000, 10000):
        for s, name in zip(new_stores(), BOX):
            s.clear()
            c = wait_ready(s.kind, s.port)
            if s.kind is Valkey:
                c.command("BGREWRITEAOF") if "aof" in name else None
                time.sleep(1.5 if "aof" in name else 0)
                empty = used_memory(c)
            for i in range(size):
                s.set(f"key|v1|{i}", entries[i % 500])
            row = {"container_memory": docker("stats", "--no-stream", "--format", "{{.MemUsage}}", name).split(" / ")[0]}
            if s.kind is Valkey:
                row["data_memory_bytes"] = used_memory(c) - empty
                row["disk_bytes"] = int(docker("exec", name, "sh", "-c", "du -sb /data/appendonlydir 2>/dev/null | cut -f1").split()[0]) if "aof" in name else 0
            else:
                row["disk_bytes"] = int(c.sql("SELECT pg_total_relation_size('saved_query')")[0])
            out[f"{name}/{size}"] = row
    # maxmemory: 1,728 keys (108 specs x 16 kinds) in uniform order, room for a part of them
    kinds, (port, *_) = 108 * 16, BOX["lab057-valkey"]
    c = wait_ready(Valkey, port)
    c.clear()
    empty = used_memory(c)
    for i in range(kinds):
        c.set(f"key|v1|{i}", entries[i % 500])
    full, out["small_memory"] = used_memory(c) - empty, []
    for room in (None, 0.75, 0.5, 0.25):
        for seed in range(ROUNDS):
            c.command("CONFIG", "SET", "maxmemory", "0")
            c.clear()
            c.command("CONFIG", "SET", "maxmemory-policy", "allkeys-lru")
            c.command("CONFIG", "SET", "maxmemory", str(int(empty + room * full)) if room else "0")
            rng, hits = random.Random(f"{SEED}/{seed}"), 0
            for n in range(3 * kinds):
                k = rng.randrange(kinds)
                if c.get(f"key|v1|{k}") is not None:
                    hits += n >= 2 * kinds
                else:
                    c.set(f"key|v1|{k}", entries[k % 500])
            out["small_memory"].append({"room": room, "seed": seed, "reuse": hits / kinds, "evicted_total": int(next(l.split(":")[1] for l in c.command("INFO", "stats").decode().splitlines() if l.startswith("evicted_keys:")))})
    c.command("CONFIG", "SET", "maxmemory", "0")
    say("space")
    return out


def part_restart(pool, neo):
    """100 requests a day over 432 keys; the store restarts after request 550. Compared with the same stream without a restart."""
    out, text = [], entry(pool, 0)
    for name in ("S1", "S2", "S3", "S4"):
        for how in ("restart", "kill"):
            for seed in range(ROUNDS):
                rng = random.Random(f"{SEED}/{seed}")
                keys, runs = [f"key|v1|{rng.randrange(432)}" for _ in range(1000)], []
                for interrupted in (False, True):
                    m = fresh_methods()[name]
                    hits = []
                    for i, k in enumerate(keys):
                        if i and i % 100 == 0:
                            m.new_day()
                        if interrupted and i == 550:
                            for box in USES[name]:
                                docker(*(("restart", "-t", "10", box) if how == "restart" else ("kill", box)))
                                if how == "kill":
                                    docker("start", box)
                                wait_ready(BOX[box][-1], BOX[box][0])
                            m = fresh_after(name)
                        hits.append(m.by_key.get(k) is not None)
                        if not hits[-1]:
                            m.by_key.set(k, text)
                    runs.append(hits)
                plain, cut = runs
                differ = [i for i in range(550, 1000) if plain[i] != cut[i]]
                out.append({"method": name, "how": how, "seed": seed, "reuse_next_50": sum(cut[550:600]) / 50, "reuse_next_50_without": sum(plain[550:600]) / 50,
                            "extra_calls": len(differ), "requests_until_same": differ[-1] - 549 if differ else 0})
        say("restart", name)
    return out


def fresh_after(name):
    return methods(*new_stores())[name]


def part_down(pool, neo):
    """The stores stop after request 30 of 60. From there every method must give the answers and query calls of S0."""
    asked, out = [r for day in trace(pool, 0.30) for r in day][:60], {}
    all_ms = fresh_methods()
    s0 = [all_ms["S0"].handle(r, neo) for r in asked]
    for name in USES:
        m = fresh_methods()[name]
        got = [m.handle(r, neo) for r in asked[:30]]
        for box in USES[name]:
            docker("stop", "-t", "5", box)
        got += [m.handle(r, neo) for r in asked[30:]]
        after = list(zip(got[30:], s0[30:]))
        out[name] = {"answered": sum(g["items"] is not None for g, _ in after), "s0_answered": sum(z["items"] is not None for _, z in after),
                     "same_items": sum(g["items"] == z["items"] for g, z in after), "requests": len(after),
                     "query_calls": sum(g["calls"]["query"] for g, _ in after), "s0_query_calls": sum(z["calls"]["query"] for _, z in after),
                     "store_wait_max_s": max(g["store"] for g, _ in after), "store_wait_sum_s": sum(g["store"] for g, _ in after)}
        for box in USES[name]:
            docker("start", box)
            wait_ready(BOX[box][-1], BOX[box][0])
        time.sleep(1)
    say("down", out)
    return out


def part_together(pool, neo):
    r, out = next(x for x in pool if x["query"] and x["key"] and x["normal"]), {}
    for name in ("S0", *USES):
        counts = []
        for _ in range(ROUNDS):
            m, bar = fresh_methods(sleep=0.3)[name], threading.Barrier(10)

            def one(_):
                bar.wait()
                return m.handle(r, neo)["calls"]

            with ThreadPoolExecutor(10) as ex:
                calls = list(ex.map(one, range(10)))
            counts.append({"query": sum(c["query"] for c in calls), "all": sum(sum(c.values()) for c in calls)})
        out[name] = counts
    say("together", out)
    return out


def part_versions(pool, neo):
    asked, out = [r for day in trace(pool, 0.30) for r in day][:60], {}
    for versioned in (True, False):
        for name in USES:
            m = fresh_methods(versioned=versioned)[name]
            row = {}
            for r in asked:
                m.handle(r, neo)
            for change in ("schema", "data"):
                m.reset_counts()
                setattr(m, change, "new")
                for r in asked:
                    m.handle(r, neo)
                row[change] = m.stale
            out[f"{name}/{'version in key' if versioned else 'planted error: no version'}"] = row
    say("versions", out)
    return out


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    neo, pool = Neo(sys.argv[2]), requests(sys.argv[1])
    names = sys.argv[3:] or ["replay", "lookup", "space", "restart", "down", "together", "versions"]
    result = {"date": time.strftime("%Y-%m-%d"), "python": sys.version.split()[0], "docker": docker("version", "--format", "{{.Server.Version}}")}
    try:
        start()
        result["versions_used"] = {n: wait_ready(b[-1], b[0]).version() for n, b in BOX.items()}
        for n in names:
            t = time.time()
            result[n] = globals()["part_" + n](pool, neo)
            say(n, "took", round(time.time() - t), "s")
    finally:
        stop()
    print(json.dumps(result, ensure_ascii=False, indent=1))
