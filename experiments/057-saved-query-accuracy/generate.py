"""Experiment 057: collect the LLM responses. Nothing is judged here; score.py reads the saved text.

  python -B generate.py <folder that holds the PoC checkout under the name Rec> pilot|main

For each condition: one normalization (A), one normalization that also returns a reuse key (B, key kind b), three query generations.
The PoC's own functions build every prompt and check every answer. The key instruction is added after the unchanged PoC prompt.
Finished calls are found by their tag and not repeated, so an interrupted run can be continued.
"""
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import json
import sys
import types

import llm

HERE = Path(__file__).resolve().parent
REPEATS, WORKERS = 3, 8
CACHE_SPLIT = "\nREQUEST SPEC: "            # everything before it is the same for all conditions of a spec
OPERATORS = {"eq": "equal to one value, or to one whole range", "ge": "at least", "le": "at most", "gt": "more than", "lt": "less than",
             "between": "from one value to another", "in": "one of several values", "contains": "the stored range contains the value"}
TARGETS = {"value": "the single number of the spec", "whole_range": "a stored range as a whole", "lower_bound": "lower end of a stored range",
           "upper_bound": "upper end of a stored range", "capacity": "total capacity", "word_count": "number of addresses", "bit_width": "bits per address",
           "converter_count": "number of converters", "resolution_bits": "converter resolution in bits"}
GOLD_TARGET = {"값": "value", "구간": "whole_range", "하한": "lower_bound", "상한": "upper_bound", "전체 용량": "capacity", "주소 수": "word_count",
               "비트 폭": "bit_width", "A/D 개수": "converter_count", "A/D 비트 수": "resolution_bits"}
KEY_TEXT = ("\n\nAlso add one more field to the same JSON object: \"reuse_key\":{\"target\":\"...\",\"operator\":\"...\",\"value_count\":1}. "
            "It describes the form of the condition, not its values. target is one of " + json.dumps(TARGETS) + ". operator is one of " + json.dumps(OPERATORS)
            + ". value_count is how many numbers the user gave.")


class Tagged:
    """What the PoC sees as its llm. Reuses a saved answer with the same tag, otherwise calls the model."""

    def __init__(self, client, saved, tag, extra=""):
        self.client, self.saved, self.tag, self.extra = client, saved, tag, extra

    def invoke(self, prompt):
        if self.tag in self.saved:
            return llm.unfence(self.saved[self.tag]["text"])
        if self.client is None:
            raise KeyError(self.tag)
        return self.client.invoke(prompt + self.extra, self.tag, CACHE_SPLIT)


def saved_rows(stage):
    return {row["tag"]: row for f in sorted(llm.RAW.glob(f"{stage}-*.jsonl")) for row in map(json.loads, f.read_text(encoding="utf-8").splitlines())}


def poc(folder):
    sys.path.insert(0, folder)
    sys.modules.setdefault("langchain_openai", types.SimpleNamespace(ChatOpenAI=object))
    from Rec.recommend.numerical.code.agent import search_agent
    schemas = json.loads((Path(folder) / "Rec/load/schema/generated/NumericalSpecSchemas.json").read_text(encoding="utf-8-sig"))
    return search_agent, {f"{s['source']}_{s['source_spec_id']}": s for s in schemas}


def work_list(stage):
    data = json.loads((HERE / "sample.json").read_text(encoding="utf-8"))
    if stage == "pilot":
        return [(s, s["conditions"][i]) for s in data["pilot"] for i in (0, 4, 8)]      # one condition of each kind
    ok = json.loads((HERE / "load_check.json").read_text(encoding="utf-8"))["specs"]
    return [(s, c) for s in data["specs"] if ok[s["spec_id"]]["ok"] for c in s["conditions"]]


def attempt(f):
    try:
        return f(), None
    except (ValueError, KeyError, TypeError, AttributeError) as e:        # the PoC would fail on this answer too
        return None, f"{type(e).__name__}: {e}"


def run_condition(agent, schema, spec, c, client, saved):
    """-> normalization, key, three generations; each as (result, error)."""
    request = (spec["spec_name"], c["context"], c["request_value"])
    normal = attempt(lambda: agent.normalize_condition(*request, schema, Tagged(client, saved, f"{c['id']}/normalize")))
    keyed = attempt(lambda: agent.normalize_condition(*request, schema, Tagged(client, saved, f"{c['id']}/key", KEY_TEXT)))
    queries = []
    for i in range(1, REPEATS + 1):
        if normal[0] is None:
            queries.append((None, "no normalization"))
        else:
            queries.append(attempt(lambda: agent.generate_read_query(schema["source"], schema, *request, normal[0]["normalized_condition"],
                                                                     Tagged(client, saved, f"{c['id']}/query{i}"))))
    return normal, keyed, queries


def main(folder, stage):
    agent, schemas = poc(folder)
    client, saved, by_spec = llm.Haiku(stage, max_tokens=16000), saved_rows(stage), {}
    for s, c in work_list(stage):
        by_spec.setdefault(s["spec_id"], []).append((s, c))

    def one_spec(rows):                                       # conditions of a spec in a row, so that the cached prefix is still warm
        for s, c in rows:
            run_condition(agent, schemas[s["spec_id"]], s, c, client, saved)
        return rows[0][0]["spec_id"]

    with ThreadPoolExecutor(WORKERS) as pool:
        for spec_id in pool.map(one_spec, by_spec.values()):
            print(spec_id, "done, spent", round(llm.spent(), 3), flush=True)


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    main(*sys.argv[1:3])
