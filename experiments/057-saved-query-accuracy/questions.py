"""Experiment 057, stage 2: does the LLM read the same condition out of the same question every time?

  python -B questions.py <folder that holds Rec> ask       # LLM: 40 questions x 5 runs, the PoC's own splitting and parsing
  python -B questions.py <folder that holds Rec> count > questions.json

Saving by exact condition (Q and R) only works when spec, context and value come out letter for letter the same.
"""
from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor
from itertools import permutations
from pathlib import Path
from statistics import mean
import json
import random
import sys
import types

import generate as G
import llm

QUESTIONS, RUNS, SEED, WORKERS = 40, 5, 57, 8


def chosen(folder):
    tests = json.loads((Path(folder) / "Rec/test/test.json").read_text(encoding="utf-8-sig"))["tests"]
    pool = [t for t in tests if any(s["type"] == "numerical" for s in t["used_specs"])]
    return len(pool), sorted(random.Random(SEED).sample(pool, QUESTIONS), key=lambda t: t["test_id"])


def one_run(request_agent, spec_agent, question, client, saved, tag):
    """The PoC's split_request and parse_request; only the function that calls the model is swapped. -> [(tag, parsed or None)]"""
    step = {"tag": f"{tag}/split"}

    def ask(prompt, model):
        text = llm.unfence(saved[step["tag"]]["text"]).content if step["tag"] in saved else client.invoke(prompt, step["tag"]).content if client else None
        if text is None:
            raise KeyError(step["tag"])
        parsed = json.loads(text)
        if not isinstance(parsed, dict):
            raise ValueError("not an object")
        return parsed

    agent = request_agent.MultiSpecRequestAgent("unused")
    parts, error = G.attempt(lambda: split(agent, ask, question))
    if error:
        return None
    out = []
    for i, part in enumerate(parts):
        step["tag"] = f"{tag}/parse{i + 1}"
        out.append((step["tag"], G.attempt(lambda: parse(spec_agent, ask, part["spec_request"]))[0]))
    return out


class Patched:
    """The PoC module with its own openai_json replaced, private to one call, so that threads do not disturb each other."""

    def __init__(self, function, ask):
        self.f = types.FunctionType(function.__code__, {**function.__globals__, "openai_json": ask}, function.__name__, function.__defaults__, function.__closure__)


def split(agent, ask, question):
    return Patched(type(agent).split_request, ask).f(agent, question)[0]


def parse(module, ask, text):
    return Patched(module.parse_request, ask).f(text, "unused")


def agents(folder):
    G.poc(folder)
    from Rec.recommend.candidate.code.agent import request_agent
    from Rec.recommend.node.code.agent import spec_agent
    return request_agent, spec_agent


def ask(folder):
    modules, client, saved = agents(folder), llm.Haiku("questions", max_tokens=8000), G.saved_rows("questions")
    jobs = [(t, r) for t in chosen(folder)[1] for r in range(1, RUNS + 1)]
    with ThreadPoolExecutor(WORKERS) as pool:
        list(pool.map(lambda j: one_run(*modules, j[0]["question"], client, saved, f"{j[0]['test_id']}/{j[1]}"), jobs))
    print("spent", round(llm.spent(), 3))


def agreement(runs, key):
    """Share of the keys of one run that another run of the same question also produced, over all ordered pairs of runs."""
    found = []
    for a, b in permutations(runs, 2):
        if a:
            found += [key(x) in {key(y) for y in b or []} for x in a]
    return found


def count(folder):
    modules, saved = agents(folder), G.saved_rows("questions")
    size, tests = chosen(folder)
    exact, loose, records, failed, same_number, per_question = [], [], [], 0, 0, []
    for t in tests:
        runs = []
        for r in range(1, RUNS + 1):
            got = one_run(*modules, t["question"], None, saved, f"{t['test_id']}/{r}")
            failed += got is None or any(p is None for _, p in got)
            runs.append([p for _, p in got or [] if p and p["type"] == "numerical"])
            if got:
                head = saved[f"{t['test_id']}/{r}/split"]
                for tag, p in got:
                    if p and p["type"] == "numerical":
                        records.append({"seconds": head["seconds"] / len(got) + saved[tag]["seconds"], "usd": (head["usd"]) / len(got) + saved[tag]["usd"]})
        text = lambda v: json.dumps(v, ensure_ascii=False)
        full = agreement(runs, lambda p: (p["spec"], p.get("context", ""), text(p.get("value"))))
        part = agreement(runs, lambda p: (p.get("context", ""), text(p.get("value"))))
        value = agreement(runs, lambda p: text(p.get("value")))
        if full:
            per_question.append({"test": t["test_id"], "exact": mean(full), "context_and_value": mean(part), "value": mean(value)})
        same_number += len({len(r) for r in runs}) == 1
    return {"pool": size, "questions": len(tests), "runs": RUNS, "calls": len(saved), "usd": sum(r["usd"] for r in saved.values()), "failed_runs": failed,
            "same_number_of_conditions": same_number, "same_key": {k: mean(q[k] for q in per_question) for k in ("exact", "context_and_value", "value")},
            "questions_always_the_same": sum(q["exact"] == 1 for q in per_question), "per_question": per_question,
            "analysis_per_condition": {"seconds_mean": mean(r["seconds"] for r in records), "usd_mean": mean(r["usd"] for r in records), "records": [[round(r["seconds"], 4), r["usd"]] for r in records]}}


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    if sys.argv[2] == "ask":
        ask(sys.argv[1])
    else:
        print(json.dumps(count(sys.argv[1]), ensure_ascii=False, indent=1))
