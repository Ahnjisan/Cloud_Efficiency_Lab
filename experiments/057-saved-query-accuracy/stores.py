"""Experiment 057, stage 3: the seven ways of saving, S0 to S6, behind one request handler.

LLM answers, their seconds and tokens come from the saved stage 1 calls. Store and Neo4j are called for real.
The two small socket clients come from experiment 056, which is only read.
"""
from pathlib import Path
import importlib.util
import json
import socket
import struct
import subprocess
import threading
import time

import reuse

_spec = importlib.util.spec_from_file_location("measure056", Path(__file__).resolve().parent.parent / "056-generated-query-reuse" / "measure.py")
m056 = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(m056)
CONNECT, READ, RETRY = 0.3, 2.0, 5.0             # seconds; after a failure the store is left alone for RETRY seconds


class Valkey(m056.Valkey):
    def __init__(self, port):
        self.s = socket.create_connection(("127.0.0.1", port), timeout=CONNECT)
        self.s.settimeout(READ)
        self.s.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)
        self.f = self.s.makefile("rb")
        if self.command("PING") != b"PONG":
            raise OSError("not ready")

    def set(self, k, v):
        self.command("SET", k, v)

    def clear(self):
        self.command("FLUSHALL")


class Postgres(m056.Postgres):
    def __init__(self, port):
        self.s = socket.create_connection(("127.0.0.1", port), timeout=CONNECT)
        self.s.settimeout(READ)
        self.s.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)
        self.f = self.s.makefile("rb")
        body = struct.pack("!i", 196608) + b"user\0postgres\0database\0postgres\0\0"
        self.s.sendall(struct.pack("!i", len(body) + 4) + body)
        self.rows()
        self.sql("SET client_min_messages = error")
        self.sql("CREATE TABLE IF NOT EXISTS saved_query (k text PRIMARY KEY, v text NOT NULL)")      # text, because jsonb reorders keys
        self.prepare()

    def set(self, k, v):
        quote = lambda t: "'" + t.replace("'", "''") + "'"
        self.sql(f"INSERT INTO saved_query VALUES ({quote(k)}, {quote(v)}) ON CONFLICT (k) DO UPDATE SET v = excluded.v")

    def clear(self):
        self.sql("TRUNCATE saved_query")


class Store:
    """One connection per thread. Any failure means "nothing saved", never an error for the request."""

    def __init__(self, kind, port):
        self.kind, self.port, self.local, self.down_until, self.failures = kind, port, threading.local(), 0.0, 0

    def _do(self, action):
        if time.monotonic() < self.down_until:
            return None
        try:
            if getattr(self.local, "c", None) is None:
                self.local.c = self.kind(self.port)
            return action(self.local.c)
        except (OSError, RuntimeError, struct.error, ValueError, IndexError):
            self.local.c, self.down_until = None, time.monotonic() + RETRY
            self.failures += 1
            return None

    def get(self, k):
        v = self._do(lambda c: c.get(k))
        return None if v is None else v.decode("utf-8")

    def set(self, k, v):
        self._do(lambda c: c.set(k, v))

    def clear(self):
        self.kind(self.port).clear()


class Tiered:
    """S4: Valkey first, then PostgreSQL; what PostgreSQL finds is copied to Valkey."""

    def __init__(self, front, back):
        self.front, self.back = front, back

    def get(self, k):
        v = self.front.get(k)
        if v is None:
            v = self.back.get(k)
            if v is not None:
                self.front.set(k, v)
        return v

    def set(self, k, v):
        self.back.set(k, v)
        self.front.set(k, v)


def exact_text(req):
    return json.dumps([req["spec"]["spec_id"], req["c"]["context"], req["c"]["request_value"]], ensure_ascii=False)


class Method:
    """by_key: saved query for the same K2. by_text: saved query for the same wording (S6). results: saved item list for the same wording (S5)."""

    def __init__(self, name, by_key=None, by_text=None, results=None, daily=(), sleep=0.0, versioned=True):
        self.name, self.by_key, self.by_text, self.results, self.daily, self.sleep, self.versioned = name, by_key, by_text, results, daily, sleep, versioned
        self.schema, self.data, self.shadow, self.lock = "v1", "d1", {}, threading.Lock()
        self.reset_counts()

    def reset_counts(self):
        self.stale = self.changed = 0

    def new_day(self):
        for s in self.daily:
            s.clear()

    def _get(self, store, key, clock):
        start = time.perf_counter()
        text = store.get(key)
        clock["store"] += time.perf_counter() - start
        if text is None:
            return None
        value = json.loads(text)
        with self.lock:
            self.stale += value["schema"] != self.schema or value.get("data", self.data) != self.data
            self.changed += self.shadow.get((id(store), key), text) != text
        return value

    def _set(self, store, key, value, clock):
        text = json.dumps(value, ensure_ascii=False)
        with self.lock:
            self.shadow[id(store), key] = text
        start = time.perf_counter()
        store.set(key, text)
        clock["store"] += time.perf_counter() - start

    def _llm(self, call, out, name):
        out["llm"] += call["seconds"]
        out["usd"] += call["usd_plain"]
        out["usd_cached"] += call["usd"]
        out["calls"][name] += 1
        if self.sleep:
            time.sleep(self.sleep)

    def handle(self, req, neo):
        out = {"llm": 0.0, "store": 0.0, "neo": 0.0, "usd": 0.0, "usd_cached": 0.0, "calls": {"normalize": 0, "key": 0, "query": 0}, "from": "new", "items": None}
        version = self.schema if self.versioned else "-"
        text = f"{version}|{exact_text(req)}"

        def search(query, params):
            start = time.perf_counter()
            found = neo(query, params)
            out["neo"] += time.perf_counter() - start
            return found

        if self.results:
            hit = self._get(self.results, f"result|{self.data if self.versioned else '-'}|{text}", out)
            if hit:
                return {**out, "from": "result", "items": hit["items"]}
        if self.by_text:
            hit = self._get(self.by_text, f"text|{text}", out)
            if hit:
                return {**out, "from": "text", "items": search(hit["query"], hit["params"])}

        self._llm(req["calls"]["key" if self.by_key else "normalize"], out, "key" if self.by_key else "normalize")
        slot = numbers = None
        if self.by_key and req["key"] and req["normal"]:
            slot = f"key|{version}|{req['spec']['spec_id']}|{'|'.join(map(str, req['key']))}"
            hit = self._get(self.by_key, slot, out)
            try:
                numbers = reuse.quantities(req["normal"], req["spec"]["spec_name"], req["c"]["context"])
                if hit:
                    params = reuse.substitute(hit["query"], hit["params"], [tuple(q) for q in hit["numbers"]], numbers)
                    out["from"], out["items"] = "key", search(hit["query"], params)
            except reuse.NotReusable:
                pass
            slot = None if hit else slot                                 # the first saved query stays

        if out["from"] == "new" and req["normal"]:
            self._llm(req["calls"]["query"], out, "query")
            if req["query"]:
                query, params = req["query"]
                out["items"] = search(query, params)
                if out["items"] is not None:                             # a query that failed is never saved
                    saved = {"schema": self.schema, "query": query, "params": params}
                    if slot and numbers is not None:
                        self._set(self.by_key, slot, {**saved, "numbers": numbers}, out)
                    if self.by_text:
                        self._set(self.by_text, f"text|{text}", saved, out)
        if self.results and out["items"] is not None:
            self._set(self.results, f"result|{self.data if self.versioned else '-'}|{text}", {"schema": self.schema, "data": self.data, "items": out["items"]}, out)
        return out


def methods(cache, durable, table, **options):
    """cache: Valkey without persistence, durable: Valkey with it, table: PostgreSQL."""
    return {"S0": Method("S0", **options), "S1": Method("S1", by_key=cache, daily=(cache,), **options), "S2": Method("S2", by_key=durable, **options),
            "S3": Method("S3", by_key=table, **options), "S4": Method("S4", by_key=Tiered(cache, table), daily=(cache,), **options),
            "S5": Method("S5", by_key=cache, results=cache, daily=(cache,), **options), "S6": Method("S6", by_text=table, **options)}


def docker(*args):
    r = subprocess.run(["docker", *args], capture_output=True, text=True, encoding="utf-8")
    if r.returncode:
        raise RuntimeError(r.stderr.strip()[-300:])
    return r.stdout.strip()


def wait_ready(kind, port, seconds=60):
    end = time.monotonic() + seconds
    while True:
        try:
            return kind(port)
        except (OSError, RuntimeError, struct.error):
            if time.monotonic() > end:
                raise
            time.sleep(0.1)
