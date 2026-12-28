"""Experiment 056: local lookup latency and restart survival of Valkey (no persistence) and PostgreSQL 16.

One container at a time, 512 MiB each, published on 127.0.0.1 only. Standard library only: both stores are
read through a small socket client over one connection. Only the containers, volumes and images that this
script created are removed; an image that was already on the machine is kept.

  py -3 -B measure.py > measurement.json                     # needs Docker, about 4 minutes
  py -3 -B measure.py --posthoc > measurement_posthoc.json   # added after H3 was judged; does not change it
"""
from datetime import date
import json
import random
import socket
import struct
import subprocess
import sys
import time

MEMORY = "512m"
SIZES = (432, 10_000)          # 108 schemas x 4 condition kinds, and a larger table
KINDS = ("ge", "le", "between", "eq")
VALUE_BYTES = 1024
WARMUP, LOOKUPS, RUNS, SEED = 500, 5000, 3, 56
STORES = {
    "valkey": {"image": "valkey/valkey:8", "name": "cel-056-valkey", "port": 6396, "inner": 6379, "data": "/data", "env": [],
               "args": ["valkey-server", "--save", "", "--appendonly", "no"]},
    "postgres": {"image": "postgres:16", "name": "cel-056-postgres", "port": 5496, "inner": 5432, "data": "/var/lib/postgresql/data",
                 "env": ["-e", "POSTGRES_HOST_AUTH_METHOD=trust"], "args": []},
}


def key(i):
    return f"v1|{i // 4}|{KINDS[i % 4]}"


def value(i):
    """About 1 KB of JSON that is different for every key."""
    rng = random.Random(i)
    head = {"params": ["low", "high"], "query": ""}
    room = VALUE_BYTES - len(json.dumps(head))
    head["query"] = "".join(rng.choice("abcdefghijklmnopqrstuvwxyz ().:") for _ in range(room))
    return json.dumps(head)


class Valkey:
    def __init__(self, port):
        self.s = socket.create_connection(("127.0.0.1", port), timeout=10)
        self.s.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)
        self.f = self.s.makefile("rb")
        if self.command("PING") != b"PONG":
            raise OSError("not ready")

    def command(self, *args):
        parts = [a.encode() for a in args]
        self.s.sendall(b"*%d\r\n" % len(parts) + b"".join(b"$%d\r\n%s\r\n" % (len(p), p) for p in parts))
        line = self.f.readline()
        if not line:
            raise OSError("closed")
        kind, rest = line[:1], line[1:-2]
        if kind == b"-":
            raise RuntimeError(rest.decode())
        if kind == b"$":
            return None if rest == b"-1" else self.f.read(int(rest) + 2)[:-2]
        return rest

    def load(self, n):
        self.command("FLUSHALL")
        for i in range(n):
            self.command("SET", key(i), value(i))

    def prepare(self):
        pass

    def get(self, k):
        return self.command("GET", k)

    def count(self):
        return int(self.command("DBSIZE"))

    def version(self):
        text = self.command("INFO", "server").decode()
        return next(line.split(":")[1].strip() for line in text.splitlines() if line.startswith("valkey_version"))


class Postgres:
    """Wire protocol 3.0, trust authentication, extended query with a named prepared statement."""

    def __init__(self, port):
        self.s = socket.create_connection(("127.0.0.1", port), timeout=30)
        self.s.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)
        self.f = self.s.makefile("rb")
        body = struct.pack("!i", 196608) + b"user\0postgres\0database\0postgres\0\0"
        self.s.sendall(struct.pack("!i", len(body) + 4) + body)
        self.rows()

    @staticmethod
    def message(kind, body=b""):
        return kind + struct.pack("!i", len(body) + 4) + body

    def rows(self):
        """Read until ReadyForQuery; return the first column of every row."""
        out, error = [], None
        while True:
            head = self.f.read(5)
            if len(head) < 5:
                raise OSError("closed")
            kind, body = head[:1], self.f.read(struct.unpack("!i", head[1:])[0] - 4)
            if kind == b"D":
                size = struct.unpack("!i", body[2:6])[0]
                out.append(body[6:6 + size])
            elif kind == b"E":
                error = body.replace(b"\0", b" ").decode(errors="replace")
            elif kind == b"R" and struct.unpack("!i", body[:4])[0] != 0:
                raise RuntimeError("unexpected authentication request")
            elif kind == b"Z":
                if error:
                    raise RuntimeError(error)
                return out

    def sql(self, text):
        self.s.sendall(self.message(b"Q", text.encode() + b"\0"))
        return self.rows()

    def load(self, n):
        self.sql("DROP TABLE IF EXISTS saved_query")
        self.sql("CREATE TABLE saved_query (k text PRIMARY KEY, v jsonb NOT NULL)")
        for start in range(0, n, 500):
            self.sql("INSERT INTO saved_query VALUES " + ",".join(f"('{key(i)}','{value(i)}')" for i in range(start, min(n, start + 500))))
        self.sql("VACUUM ANALYZE saved_query")

    def prepare(self):
        self.s.sendall(self.message(b"P", b"get\0SELECT v FROM saved_query WHERE k = $1\0" + struct.pack("!h", 0)) + self.message(b"S"))
        self.rows()

    def get(self, k):
        p = k.encode()
        bind = b"\0get\0" + struct.pack("!hhi", 0, 1, len(p)) + p + struct.pack("!h", 0)
        self.s.sendall(self.message(b"B", bind) + self.message(b"E", b"\0" + struct.pack("!i", 0)) + self.message(b"S"))
        found = self.rows()
        return found[0] if found else None

    def ping(self):
        """A round trip that reads no table: Sync -> ReadyForQuery."""
        self.s.sendall(self.message(b"S"))
        self.rows()

    def count(self):
        return int(self.sql("SELECT count(*) FROM saved_query")[0])

    def version(self):
        return self.sql("SHOW server_version")[0].decode().split()[0]


CLIENT = {"valkey": Valkey, "postgres": Postgres}


def docker(*args, check=True):
    return subprocess.run(["docker", *args], capture_output=True, text=True, encoding="utf-8", check=check).stdout.strip()


def has_image(image):
    return bool(docker("images", "-q", image))


def connect(store, seconds=90):
    """PostgreSQL restarts once during its first start, so ask for two good connections one second apart."""
    end, good = time.time() + seconds, 0
    while time.time() < end:
        try:
            c = CLIENT[store](STORES[store]["port"])
            good += 1
            if good == 2:
                return c
            c.s.close()
            time.sleep(1)
        except (OSError, RuntimeError):
            good = 0
            time.sleep(0.5)
    raise RuntimeError(f"{store} did not start")


def percentiles(ns):
    v = sorted(ns)
    return {f"p{p}_ms": round(v[int(len(v) * p / 100)] / 1e6, 3) for p in (50, 95, 99)}


def lookups(c, n, count, rng):
    keys = [key(rng.randrange(n)) for _ in range(count)]
    times, wrong = [], 0
    for k in keys:
        start = time.perf_counter_ns()
        got = c.get(k)
        times.append(time.perf_counter_ns() - start)
        if got is None or not VALUE_BYTES - 64 <= len(got) <= VALUE_BYTES + 64:
            wrong += 1
    return times, wrong


def measure_store(store):
    s = STORES[store]
    volume = s["name"] + "-data"
    if docker("ps", "-aq", "--filter", f"name=^{s['name']}$") or docker("volume", "ls", "-q", "--filter", f"name=^{volume}$"):
        raise SystemExit(f"{s['name']} already exists; remove it by hand first")
    image_was_here = has_image(s["image"])
    out = {"image": s["image"], "image_already_present": image_was_here, "sizes": {}}
    try:
        if not image_was_here:
            docker("pull", "-q", s["image"])
        docker("volume", "create", volume)
        docker("run", "-d", "--name", s["name"], "--memory", MEMORY, "-p", f"127.0.0.1:{s['port']}:{s['inner']}",
               "-v", f"{volume}:{s['data']}", *s["env"], s["image"], *s["args"])
        for n in SIZES:
            c = connect(store)
            out["version"] = c.version()
            c.load(n)
            c.prepare()
            rng = random.Random(f"{SEED}|{n}")
            lookups(c, n, WARMUP, rng)
            runs = []
            for r in range(RUNS):
                times, wrong = lookups(c, n, LOOKUPS, rng)
                runs.append({"run": r + 1, "lookups": len(times), "wrong_or_missing_values": wrong, **percentiles(times), "max_ms": round(max(times) / 1e6, 3)})
                print(store, n, runs[-1], file=sys.stderr)
            memory = docker("stats", "--no-stream", "--format", "{{.MemUsage}}", s["name"])
            before = c.count()
            c.s.close()
            docker("restart", s["name"])
            c = connect(store)
            out["sizes"][str(n)] = {"runs": runs, "container_memory": memory, "keys_before_restart": before, "keys_after_restart": c.count()}
            c.s.close()
    finally:
        docker("rm", "-f", s["name"], check=False)
        docker("volume", "rm", volume, check=False)
        if not image_was_here:
            docker("rmi", s["image"], check=False)
    out["cleanup"] = {"container_removed": docker("ps", "-aq", "--filter", f"name=^{s['name']}$") == "",
                      "volume_removed": docker("volume", "ls", "-q", "--filter", f"name=^{volume}$") == "",
                      "image": "kept (was here before)" if image_was_here else ("removed" if not has_image(s["image"]) else "NOT removed")}
    return out


def posthoc():
    """PostgreSQL, 10,000 keys: alternate a lookup and an empty round trip, to see whether slow tails come from the lookup."""
    s, n = STORES["postgres"], SIZES[1]
    volume = s["name"] + "-data"
    if not has_image(s["image"]):
        raise SystemExit("postgres:16 is not on this machine")
    if docker("ps", "-aq", "--filter", f"name=^{s['name']}$") or docker("volume", "ls", "-q", "--filter", f"name=^{volume}$"):
        raise SystemExit(f"{s['name']} already exists; remove it by hand first")
    runs = []
    try:
        docker("volume", "create", volume)
        docker("run", "-d", "--name", s["name"], "--memory", MEMORY, "-p", f"127.0.0.1:{s['port']}:{s['inner']}", "-v", f"{volume}:{s['data']}", *s["env"], s["image"])
        c = connect("postgres")
        c.load(n)
        c.prepare()
        rng = random.Random(f"{SEED}|{n}")
        lookups(c, n, WARMUP, rng)
        for r in range(RUNS):
            get, ping = [], []
            for _ in range(LOOKUPS):
                k = key(rng.randrange(n))
                t0 = time.perf_counter_ns()
                c.get(k)
                t1 = time.perf_counter_ns()
                c.ping()
                get.append(t1 - t0)
                ping.append(time.perf_counter_ns() - t1)
            runs.append({"run": r + 1, "lookup": percentiles(get), "empty_round_trip": percentiles(ping)})
            print(runs[-1], file=sys.stderr)
        plan = b"\n".join(c.sql(f"EXPLAIN (ANALYZE, BUFFERS) SELECT v FROM saved_query WHERE k = '{key(1234)}'")).decode().splitlines()
        c.s.close()
    finally:
        docker("rm", "-f", s["name"], check=False)
        docker("volume", "rm", volume, check=False)
    return {"date": date.today().isoformat(), "keys": n, "lookups_per_run": LOOKUPS, "runs": runs, "explain_analyze": plan,
            "cleanup": {"container_removed": docker("ps", "-aq", "--filter", f"name=^{s['name']}$") == "",
                        "volume_removed": docker("volume", "ls", "-q", "--filter", f"name=^{volume}$") == ""}}


def main():
    return {"date": date.today().isoformat(), "docker_server": docker("version", "--format", "{{.Server.Version}}"),
            "config": {"memory_limit": MEMORY, "value_bytes": VALUE_BYTES, "warmup_lookups": WARMUP, "lookups_per_run": LOOKUPS, "runs": RUNS, "seed": SEED,
                       "connections": 1, "publish": "127.0.0.1 only"},
            "running_containers_before": len(docker("ps", "-q").split()),
            "stores": {s: measure_store(s) for s in STORES}}


if __name__ == "__main__":
    print(json.dumps(posthoc() if "--posthoc" in sys.argv else main(), indent=1))
