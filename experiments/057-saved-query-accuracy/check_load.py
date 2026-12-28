"""Experiment 057, stage 0 step 2: compare what the PoC loader stored with the source text. No LLM.

  python -B check_load.py <poc checkout> > load_check.json      (reads the graph, also writes raw/graph.json)
  python -B check_load.py <poc checkout> raw/graph.json         (same result from the saved graph)

For every item of a spec:
  link      the item has exactly one stored text, equal to the source text
  as_is     every number the conditions are about is stored as it is written
  scaled    normalized numbers are numbers of the source text, in one unit that is the same for the whole spec
  uneven    some items have no normalized number while others have one, or none has one although the source mixes units (µA and mA).
            The stored numbers alone cannot be compared with each other: a query would also have to read the unit nodes.
A spec without normalized numbers whose source uses one unit throughout (counts, for example) is fine.
"""
from collections import Counter, defaultdict
from pathlib import Path
import json
import math
import re
import sys

import sample as S

SKIP = re.compile(r"ordinal|order|index|sequence|position|(^|_)id$|base|factor|exponent|count_of|explicit", re.I)
SCALES = [10.0 ** e for e in range(-12, 13)] + [1024.0, 1024.0 ** 2, 1 / 1024, 8.0, 8e3, 8192.0, 1 / 8]


def same(a, b):
    return math.isclose(a, b, rel_tol=1e-6, abs_tol=1e-18)


def numbers(node):
    for name, v in node["p"].items():
        if SKIP.search(name):
            continue
        for x in v if isinstance(v, list) else [v]:
            if isinstance(x, bool):
                continue
            if isinstance(x, (int, float)):
                yield "normal" in name.lower() or name.startswith("canonical"), float(x)
            elif isinstance(x, str) and re.fullmatch(S.NUM, x.strip()) and not name.lower().startswith("raw_value"):
                yield "normal" in name.lower(), float(x)


def plain(text):
    return float(re.match(S.NUM, text)[0])


def check_item(spec_id, kind, raw, nodes):
    """-> (problems that need no scale, numbers in the conditions, normalized numbers)"""
    problems = []
    texts = {v for n in nodes for k, v in n["p"].items() if re.fullmatch(r"raw_?value", k, re.I) and isinstance(v, str)}
    if raw not in texts:
        problems.append("link")
    wanted = {}
    for k in (1000, 1024):
        for pairs in S.readings(spec_id, kind, raw, k).values():
            for pair in pairs:
                for n in pair:
                    if not n.implied and n.text in raw.replace(" ", "").replace("±", ""):
                        wanted.setdefault(n.text, set()).add(n.value)
    stored = [x for n in nodes for x in numbers(n)]
    everything = [v for _, v in stored]
    if any(not any(same(plain(t), v) or any(same(b, v) for b in base) for v in everything) for t, base in wanted.items()):
        problems.append("as_is")
    return problems, wanted, [v for normalized, v in stored if normalized]


def check_spec(spec_id, kind, rows, graph):
    found, items = defaultdict(list), {}
    for item, raw in rows:
        if raw.strip() == "-":
            continue
        nodes = graph.get(item, [])
        if not nodes:
            found["link"].append([item, raw, "not stored"])
            continue
        problems, wanted, normalized = check_item(spec_id, kind, raw, nodes)
        for p in problems:
            found[p].append([item, raw, sorted({v for n in nodes for _, v in numbers(n)})])
        items[item] = (raw, wanted, normalized)
    # one unit for the whole spec: the scale that explains the most items
    hit = lambda c, base, ns: any(same(b / c, n) for b in base for n in ns)
    fits = lambda c, w, ns: all(hit(c, base, ns) for base in w.values())
    usable = {i: x for i, x in items.items() if x[1] and x[2]}
    scale = max(SCALES, key=lambda c: (sum(fits(c, w, ns) for _, w, ns in usable.values()), c == 1.0)) if usable else None
    units = lambda w: " ".join(sorted({re.sub(S.NUM, "#", t) for t in w}))
    blank = Counter()
    for item, (raw, wanted, ns) in items.items():
        if not wanted:
            continue
        if ns and not any(hit(scale, base, ns) for base in wanted.values()):
            found["scaled"].append([item, raw, ns])
        elif not ns or not fits(scale, wanted, ns):
            blank[units(wanted)] += 1
    per_target = defaultdict(set)
    for _, raw in rows:
        for target, pairs in S.readings(spec_id, kind, raw, 1000).items():
            per_target[target] |= {re.sub(S.NUM, "", n.text) for pair in pairs for n in pair}
    complete = sum(1 for _, w, ns in items.values() if w) - sum(blank.values()) - len(found["scaled"])
    if blank and (complete or any(len(u) > 1 for u in per_target.values())):
        found["uneven"] = [[u, n] for u, n in blank.items()]
    found = {k: v for k, v in found.items() if v}
    return {"items": sum(r.strip() != "-" for _, r in rows), "stored": len(items), "normalized_unit_in_base_units": scale,
            "items_without_full_normalized_numbers": dict(blank), "problems": {k: sum(n for _, n in v) if k == "uneven" else len(v) for k, v in found.items()},
            "examples": {k: v[:4] for k, v in found.items()}, "ok": not found}


def read_graph():
    from neo4j import GraphDatabase
    out = defaultdict(dict)
    with GraphDatabase.driver("bolt://127.0.0.1:57687") as d, d.session() as s:
        q = ("MATCH (d:DummySpec)-[*1..5]->(n) WHERE n.item_id IS NOT NULL WITH DISTINCT d, n "
             "RETURN d.spec_source + '_' + d.spec_id AS spec, n.item_id AS item, collect({l: labels(n)[0], p: properties(n)}) AS nodes ORDER BY spec, item")
        for r in s.run(q):
            out[r["spec"]][r["item"]] = sorted(r["nodes"], key=lambda n: json.dumps(n, sort_keys=True, ensure_ascii=False))
    return out


def run(poc, graph):
    data = json.loads((Path(__file__).parent / "sample.json").read_text(encoding="utf-8"))
    _, _, rows = S.load(poc)
    return {group: {s["spec_id"]: check_spec(s["spec_id"], s["type"], rows[s["spec_id"]], graph.get(s["spec_id"], {})) for s in data[group]} for group in ("specs", "pilot")}


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8", newline="\n")
    if len(sys.argv) > 2:
        g = json.loads(Path(sys.argv[2]).read_text(encoding="utf-8"))
    else:
        g = read_graph()
        (Path(__file__).parent / "raw" / "graph.json").write_text(json.dumps(g, ensure_ascii=False, sort_keys=True), encoding="utf-8", newline="\n")
    print(json.dumps(run(sys.argv[1], g), ensure_ascii=False, indent=1))
