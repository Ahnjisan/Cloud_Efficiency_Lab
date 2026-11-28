"""Shared model for experiments 042-046: LLM call flow of a generic repair-or-buy procurement agent.

Token sizes, call flow and workload are ASSUMPTIONS (not measured). Rates come from the 2026-11-15
Seoul snapshot (pricebook.py) and procurement-agent-rates.json. No AWS calls.
"""
from decimal import Decimal as D
from pathlib import Path
import json
import math
import random

from pricebook import PriceBook, emit, money  # noqa: F401

HERE = Path(__file__).resolve().parent
MANUAL = json.loads((HERE / "procurement-agent-rates.json").read_text(encoding="utf-8"))
M = D(10 ** 6)
LIGHT, TOP = "Claude Haiku 4.5", "Claude Sonnet 4.6"
REQUESTS_PER_DAY = (50, 200, 1000)
WORKDAYS = 22
TURNS = (1, 3, 10)
BASE_TURNS = 3
SEED = 42

# Assumed token sizes.
A = {
    "tool_schema": 250, "subagent_def": 200, "user": 150, "delegate": 120, "sub_delegate": 100, "tool_call_out": 100,
    "single_system": 1500, "orch_system": 800, "mid_system": 600, "leaf_system": 400,
    "r_terms": 150, "r_repair": 150, "r_filter": 300, "r_tco": 300, "r_rfq": 200, "preview": 150,
    "final_single": 500, "final_orch": 500, "final_analysis": 200, "final_search": 400, "final_quote": 200, "final_rfq": 150,
    "leaf_final": {"full": 200, "summary": 300, "result_id": 80},
    "verify_fail_msg": 100,
    "sum_trigger": 4000, "sum_keep": 20, "sum_trim": 4000, "sum_prompt": 500, "sum_out": 300,
    "clear_trigger": 4000, "clear_keep": 3, "clear_placeholder": 5,
    "bytes_per_token": 4, "bytes_per_call_overhead": 2000,
}
PREFIX = {
    "single": A["single_system"] + 7 * A["tool_schema"],
    "orchestrator": A["orch_system"] + 3 * A["subagent_def"],
    "analysis": A["mid_system"] + 2 * A["tool_schema"],
    "search": A["mid_system"] + 2 * A["subagent_def"] + 2 * A["tool_schema"],
    "partner": A["leaf_system"] + A["tool_schema"],
    "external": A["leaf_system"] + A["tool_schema"],
    "quote": A["mid_system"] + 2 * A["subagent_def"],
    "rfq": A["leaf_system"] + A["tool_schema"],
}
NAMES = ["대한정밀", "한빛기공", "새한베어링", "동양유압", "우진모터", "성원전기", "태광공구", "금강산업"]
CATS = ["베어링", "유압펌프", "서보모터", "감속기", "센서", "절삭공구"]
REGIONS = ["경기", "인천", "충남", "경남", "부산", "대구"]
_OLD = ("InputTokenCount_Global", "OutputTokenCount_Global", "CacheReadInputTokenCount_Global", "CacheWriteInputTokenCount_Global")
_NEW = ("input_tokens_global_standard", "output_tokens_global_standard", "cache_read_tokens_global_standard", "cache_write_tokens_global_standard")


def model_rates():
    pb = PriceBook()
    out = {}
    for m, keys in (("Claude Haiku 4.5", _OLD), ("Claude Haiku 5.5", _NEW), ("Claude Sonnet 5.5", _NEW)):
        i, o, r, w = (pb.rate("AmazonBedrockFoundationModels", f"APN2-MP:APN2_{k}-Units", model=m) / M for k in keys)
        out[m] = {"in": i, "out": o, "cache_read": r, "cache_write": w}
    s = MANUAL["bedrock_claude_sonnet_4_6"]
    out[TOP] = {k: D(s[k]) / M for k in ("in", "out", "cache_read", "cache_write")}
    for m in out:
        out[m]["min_cache"] = MANUAL["prompt_cache_minimum_tokens"][m]
    return out


def tok(text):
    """Character-based estimate from experiment 041 (base ratio): ASCII / 3.5 + non-ASCII x 1.0."""
    a = sum(1 for ch in text if ord(ch) < 128)
    return math.ceil(a / 3.5 + (len(text) - a))


def vendor_rows(n, seed=SEED):
    rng = random.Random(seed)
    return [{"vendor_id": f"V{rng.randint(1, 99999):05d}", "name": f"{NAMES[i % len(NAMES)]} {i // len(NAMES) + 1}",
             "category": CATS[rng.randrange(len(CATS))], "region": REGIONS[rng.randrange(len(REGIONS))], "orders": rng.randint(0, 40),
             "avg_lead_days": rng.randint(2, 30), "avg_unit_price": rng.randint(10, 9000) * 100,
             "on_time_rate": round(rng.uniform(0.6, 1.0), 2), "last_order": f"2026-{rng.randint(1, 11):02d}-{rng.randint(1, 28):02d}",
             "score": round(rng.uniform(0.3, 0.99), 2)} for i in range(n)]


def vendor_tokens(n):
    return tok(json.dumps(vendor_rows(n), ensure_ascii=False, separators=(",", ":")))


class Sim:
    """Collects every model call of one request (all turns) and prices it."""

    def __init__(self, rates, pick=None, cache=False):
        self.rates, self.cache, self.calls, self.turn = rates, cache, [], 0
        self.pick = pick or (lambda agent, kind: LIGHT)

    def bill(self, agent, kind, segs, out, written):
        model = self.pick(agent, kind)
        r = self.rates[model]
        total = sum(t for _, t in segs)
        read = write = 0
        if self.cache and kind != "summary":
            keys = [k for k, _ in segs]
            for w in written.setdefault(model, []):     # longest earlier checkpoint that is an exact prefix
                if len(w) <= len(keys) and keys[:len(w)] == w:
                    read = max(read, sum(t for _, t in segs[:len(w)]))
            if total >= r["min_cache"]:
                write = total - read
                written[model].append(keys)
        usd = D(read) * r["cache_read"] + D(write) * r["cache_write"] + D(total - read - write) * r["in"] + D(out) * r["out"]
        self.calls.append({"turn": self.turn, "agent": agent, "kind": kind, "model": model, "input": total, "cache_read": read,
                           "cache_write": write, "output": out, "usd": usd})

    def total(self, pred=lambda c: True):
        return sum((c["usd"] for c in self.calls if pred(c)), D(0))

    def tokens(self, field, pred=lambda c: True):
        return sum(c[field] for c in self.calls if pred(c))

    def bytes(self):
        return (self.tokens("input") + self.tokens("output")) * A["bytes_per_token"] + len(self.calls) * A["bytes_per_call_overhead"]


class Agent:
    """One agent thread: prefix + message list. `policy` applies to persistent threads (experiment 044)."""

    def __init__(self, sim, name, prefix, policy="none"):
        self.sim, self.name, self.prefix, self.policy = sim, name, prefix, policy
        self.msgs, self.written, self.n, self.summaries = [], {}, 0, 0

    def add(self, kind, tokens):
        self.n += 1
        self.msgs.append((f"{self.name}:{self.n}", tokens, kind))

    def _view(self):
        if self.policy in ("summarize", "both"):
            if sum(m[1] for m in self.msgs) >= A["sum_trigger"] and len(self.msgs) > A["sum_keep"]:
                cut = len(self.msgs) - A["sum_keep"]
                while cut > 0 and self.msgs[cut][2] == "tool":
                    cut -= 1
                if cut > 0:
                    old = sum(m[1] for m in self.msgs[:cut])
                    self.sim.bill(self.name, "summary", [("summary-input", min(old, A["sum_trim"]) + A["sum_prompt"])], A["sum_out"], {})
                    self.summaries += 1
                    self.msgs = [(f"{self.name}:summary{self.summaries}", A["sum_out"], "human")] + self.msgs[cut:]
        view = self.msgs
        if self.policy in ("clear", "both") and sum(m[1] for m in view) > A["clear_trigger"]:
            tools = [i for i, m in enumerate(view) if m[2] == "tool"]
            gone = set(tools[:-A["clear_keep"]]) if len(tools) > A["clear_keep"] else set()
            view = [(k + ":cleared", A["clear_placeholder"], kind) if i in gone else (k, t, kind) for i, (k, t, kind) in enumerate(view)]
        return [(f"{self.name}:prefix", self.prefix)] + [(k, t) for k, t, _ in view]

    def call(self, out, kind="step"):
        self.sim.bill(self.name, kind, self._view(), out, self.written)
        self.add("ai", out)

    def step(self, out, result):
        self.call(out)
        self.add("tool", result)

    def final(self, out):
        self.call(out, "final")


def run_sub(sim, name, task, steps, final_out):
    a = Agent(sim, name, PREFIX[name])
    a.add("human", task)
    for out, res in steps:
        a.step(out, res)
    a.final(final_out)


def quote_branch(sim, orch):
    orch.call(A["delegate"])
    q = Agent(sim, "quote", PREFIX["quote"])
    q.add("human", A["delegate"])
    q.call(A["sub_delegate"])
    run_sub(sim, "rfq", A["sub_delegate"], [(A["tool_call_out"], A["r_rfq"])], A["final_rfq"])
    q.add("tool", A["final_rfq"])
    q.final(A["final_quote"])
    orch.add("tool", A["final_quote"])


def tree_turn(sim, orch, n, mode, rule=False):
    """One full pass: analyse the request, search vendors, draft the RFQ. `rule`: item/repair decision made without an LLM."""
    size = vendor_tokens(n)
    seen = A["preview"] if mode == "result_id" else size
    leaf_final = A["leaf_final"][mode]
    up = leaf_final + (size if mode == "full" else 0)
    orch.add("human", A["user"])
    if rule:
        orch.add("human", A["final_analysis"])          # rule result injected, no model call
    else:
        orch.call(A["delegate"])
        run_sub(sim, "analysis", A["delegate"], [(A["tool_call_out"], A["r_terms"]), (A["tool_call_out"], A["r_repair"])], A["final_analysis"])
        orch.add("tool", A["final_analysis"])
    orch.call(A["delegate"])
    s = Agent(sim, "search", PREFIX["search"])
    s.add("human", A["delegate"])
    for leaf in ("partner", "external"):
        s.call(A["sub_delegate"])
        run_sub(sim, leaf, A["sub_delegate"], [(A["tool_call_out"], seen)], leaf_final)
        s.add("tool", up)
    s.step(A["tool_call_out"], A["r_filter"])
    s.step(A["tool_call_out"], A["r_tco"])
    s.final(A["final_search"])
    orch.add("tool", A["final_search"] + (2 * size if mode == "full" else 0))
    quote_branch(sim, orch)
    orch.final(A["final_orch"])


def tree_retry(sim, orch):
    orch.add("human", A["verify_fail_msg"])
    quote_branch(sim, orch)
    orch.final(A["final_orch"])


def single_turn(sim, agent, n, mode, rule=False):
    seen = A["preview"] if mode == "result_id" else vendor_tokens(n)
    agent.add("human", A["user"])
    steps = [A["r_terms"], A["r_repair"], seen, seen, A["r_filter"], A["r_tco"], A["r_rfq"]]
    if rule:
        agent.add("human", A["final_analysis"])
        steps = steps[2:]
    for res in steps:
        agent.step(A["tool_call_out"], res)
    agent.final(A["final_single"])


def single_retry(sim, agent):
    agent.add("human", A["verify_fail_msg"])
    agent.step(A["tool_call_out"], A["r_rfq"])
    agent.final(A["final_single"])


def simulate(structure="tree", n=50, mode="summary", turns=1, cache=False, pick=None, policy="none", retries=0, rule=False,
             cold_turns=False, rates=None):
    """Run one request of `turns` turns. Returns the Sim (calls with per-call cost)."""
    sim = Sim(rates or model_rates(), pick, cache)
    name = "orchestrator" if structure == "tree" else "single"
    root = Agent(sim, name, PREFIX[name], policy)
    for t in range(1, turns + 1):
        sim.turn = t
        if cold_turns:
            root.written = {}
        (tree_turn if structure == "tree" else single_turn)(sim, root, n, mode, rule)
        for _ in range(retries):
            (tree_retry if structure == "tree" else single_retry)(sim, root)
    return sim


def monthly(usd_per_request):
    return {str(q): money(D(usd_per_request) * q * WORKDAYS) for q in REQUESTS_PER_DAY}
