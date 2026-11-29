"""Experiment 049: stage shares, accuracy bounds, cost per request and hypothesis verdicts from measurement.json (standard library only).

  py -3 -B calculate.py > result.json
"""
from decimal import Decimal as D
from pathlib import Path
import collections
import json
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "scenarios"))
sys.path.insert(0, str(HERE))
from pricebook import PriceBook, emit  # noqa: E402
from procurement_agent import LIGHT, REQUESTS_PER_DAY, WORKDAYS, model_rates, simulate, tok  # noqa: E402
import terms as T  # noqa: E402

RATES = json.loads((HERE / "rates.json").read_text(encoding="utf-8"))
BASE = "bge-m3|word|mid"
BRIDGE = (0.0, 0.3, 0.7)
TERMS_PER_REQUEST = (2, 1, 3)
NEW_TERM_SHARE = (D("0.05"), D("0.01"), D("0.20"))
AI_IN, AI_OUT = 750, 80                      # assumed tokens of one stage-4 call
REGISTRY = (100_000, 200_000)
STAGES = ("exact", "normalize", "bridge", "embedding", "small_ai")
M = D(10 ** 6)


def q(x, places="0.0001"):
    return str(D(x).quantize(D(places)))


def flow(items, recs, bridge_share):
    """Walk every internal term through the stages. Returns counts and correctness."""
    n = len(items)
    stage = collections.Counter()
    right = collections.Counter()
    ai_in5 = ai_top1 = 0
    for t, r in zip(items, recs):
        if r["e"]:
            s, ok = "exact", r["d"] == t["concept"]
        elif r["n"]:
            s, ok = "normalize", r["d"] == t["concept"]
        elif t["bridge_order"] < bridge_share and r["b"] is not None:
            s, ok = "bridge", r["b"] == t["concept"]
        elif r["c"]:
            s, ok = "embedding", r["k"][0] == t["concept"]
        else:
            s, ok = "small_ai", False
            ai_in5 += t["concept"] in r["k"]
            ai_top1 += r["k"][0] == t["concept"]
        stage[s] += 1
        right[s] += ok
    auto = sum(right[s] for s in STAGES[:4])
    return {"share": {s: round(stage[s] / n, 4) for s in STAGES}, "count": {s: stage[s] for s in STAGES},
            "correct_when_resolved": {s: None if not stage[s] else round(right[s] / stage[s], 4) for s in STAGES[:4]},
            "accuracy_upper_small_ai_perfect": round((auto + ai_in5) / n, 4), "accuracy_lower_no_small_ai": round((auto + ai_top1) / n, 4),
            "needs_person_share": round((stage["small_ai"] - ai_in5) / n, 4),
            "wrong_auto_share": round(sum(stage[s] - right[s] for s in STAGES[:4]) / n, 4)}


def embedding_only(items, recs):
    """No rules, no bridge, no small AI: every term takes the cluster of its nearest expression."""
    n = len(items)
    partner = {a: b for a, b in T.TRAP_PAIRS} | {b: a for a, b in T.TRAP_PAIRS}
    trap = [(t, r) for t, r in zip(items, recs) if t["concept"] in partner]
    by_kind = collections.defaultdict(lambda: [0, 0, 0])
    for t, r in zip(items, recs):
        k = by_kind[t["kind"]]
        k[0] += 1
        k[1] += r["k"][0] == t["concept"]
        k[2] += t["concept"] in r["k"]
    return {"top1_accuracy": round(sum(r["k"][0] == t["concept"] for t, r in zip(items, recs)) / n, 4),
            "top5_contains_truth": round(sum(t["concept"] in r["k"] for t, r in zip(items, recs)) / n, 4),
            "confident_share": round(sum(r["c"] for r in recs) / n, 4),
            "trap_terms": len(trap), "trap_terms_linked_to_partner": sum(r["k"][0] == partner[t["concept"]] for t, r in trap),
            "by_kind": {k: {"terms": v[0], "top1_accuracy": round(v[1] / v[0], 4), "top5_contains_truth": round(v[2] / v[0], 4)} for k, v in by_kind.items()}}


def data_stats():
    expr, rows = T.build()
    pieces = [T.split_phrase(r["phrase"]) for r in rows]
    flat = [p for ps in pieces for p in ps]
    growth = {}
    seen = set()
    for i, ps in enumerate(pieces, 1):
        seen.update(T.normalize(p) for p in ps)
        if i % 1000 == 0:
            growth[str(i)] = len(seen)
    items = T.internal_terms()
    return {"vendors": len(rows), "pieces": len(flat), "pieces_per_vendor": round(len(flat) / len(rows), 4), "raw_expressions": len(set(flat)),
            "expressions": len(seen), "expressions_by_vendors": growth, "tokens_per_piece": round(sum(tok(p) for p in flat) / len(flat), 3),
            "tokens_per_expression": round(sum(tok(k) for k in set(flat)) / len(set(flat)), 3),
            "concepts": len(T.CONCEPTS), "base_expressions": sum(len(c[2]) for c in T.CONCEPTS), "oov_terms": len(T.OOV),
            "internal_terms": len(items), "internal_by_kind": dict(collections.Counter(t["kind"] for t in items)),
            "internal_by_customer": dict(collections.Counter(t["customer"] for t in items)),
            "tokens_per_internal_term": round(sum(tok(t["term"]) for t in items) / len(items), 3), "examples": [r["phrase"] for r in rows[:6]]}


def rates():
    pb = PriceBook()
    light = model_rates()[LIGHT]
    k = D(1000)
    return {"embed": D(RATES["titan_text_embeddings_v2"]["on_demand_usd_per_1m_tokens"]) / M,
            "embed_batch": D(RATES["titan_text_embeddings_v2"]["batch_usd_per_1m_tokens"]) / M,
            "embed_alt": D(RATES["cohere_embed_v4"]["on_demand_usd_per_1m_tokens"]) / M,
            "ai": {LIGHT: (light["in"], light["out"]),
                   "Nova Micro": (pb.rate("AmazonBedrock", "APN2-NovaMicro-input-tokens") / k, pb.rate("AmazonBedrock", "APN2-NovaMicro-output-tokens") / k)}}


def cost(fl, r, term_tokens, model=LIGHT, terms=2, new_share=None):
    """USD per request. Stages 1-2 are free; every other term is embedded once; small-AI terms add one call."""
    share = fl["share"]
    embed = (1 - D(str(share["exact"])) - D(str(share["normalize"]))) * D(str(term_tokens)) * r["embed"]
    i, o = r["ai"][model]
    ai = D(str(share["small_ai"])) * (AI_IN * i + AI_OUT * o)
    per_request = terms * (embed + ai) * (new_share if new_share is not None else 1)
    return {"usd_per_request": str(per_request.quantize(D("0.00000001"))), "embedding_part": str((terms * embed).quantize(D("0.00000001"))),
            "monthly_usd": {str(n): q(per_request * n * WORKDAYS, "0.01") for n in REQUESTS_PER_DAY}}


def evaluate(m):
    items = m["terms"]
    stats = data_stats()
    r = rates()
    request_usd = simulate("tree", 50, "summary").total()
    configs = {}
    for key, c in m["configs"].items():
        configs[key] = {"threshold": c["threshold"], "cluster": c["cluster"], "embedding_only": embedding_only(items, c["terms"]),
                        "flow": {str(b): flow(items, c["terms"], b) for b in BRIDGE}}
    base = configs.get(BASE)
    out = {"data": stats, "measured": {"env": m["env"], "settings": m["settings"], "data": m["data"],
                                       "models": {k: {x: v[x] for x in ("repo", "dim", "pooling", "prefix", "weights_bytes", "weights_sha256", "modes", "status") if x in v}
                                                  for k, v in m["models"].items()}},
           "baseline": BASE, "configs": configs,
           "rates": {"titan_text_embeddings_v2_usd_per_1m": RATES["titan_text_embeddings_v2"], "cohere_embed_v4_usd_per_1m": RATES["cohere_embed_v4"],
                     "small_ai_usd_per_token": {k: [str(a), str(b)] for k, (a, b) in r["ai"].items()}, "small_ai_call_tokens": {"input": AI_IN, "output": AI_OUT},
                     "small_ai_call_usd": {k: str((AI_IN * a + AI_OUT * b).quantize(D("0.00000001"))) for k, (a, b) in r["ai"].items()}},
           "request_llm_usd_043": str(request_usd)}
    if base is None:
        out["hypotheses"] = {k: {"result": None} for k in ("H1_bridge_keeps_small_ai_under_10pct", "H2_trap_pairs_merged_20pct", "H3_term_cost_under_5pct_of_request")}
        return out
    tt = stats["tokens_per_internal_term"]
    costs = {}
    for b in BRIDGE:
        fl = base["flow"][str(b)]
        costs[str(b)] = {"no_store": {model: {str(n): cost(fl, r, tt, model, n) for n in TERMS_PER_REQUEST} for model in r["ai"]},
                         "store_confirmed": {str(s): cost(fl, r, tt, LIGHT, 2, s) for s in NEW_TERM_SHARE}}
    worst = {"terms_per_request": 3, "all_terms_reach_small_ai_usd": str((3 * (D(str(tt)) * r["embed"] + AI_IN * r["ai"][LIGHT][0] + AI_OUT * r["ai"][LIGHT][1])).quantize(D("0.00000001")))}
    worst["share_of_request"] = q(D(worst["all_terms_reach_small_ai_usd"]) / request_usd)
    once = {}
    for v in REGISTRY:
        upper_tokens = D(v) * D(str(stats["pieces_per_vendor"])) * D(str(stats["tokens_per_piece"]))
        lower_tokens = D(stats["expressions"]) * D(str(stats["tokens_per_expression"]))
        once[str(v)] = {"lower_distinct_expressions": stats["expressions"], "lower_tokens": int(lower_tokens), "lower_usd": str((lower_tokens * r["embed"]).quantize(D("0.000001"))),
                        "upper_pieces_no_dedup": int(D(v) * D(str(stats["pieces_per_vendor"]))), "upper_tokens": int(upper_tokens),
                        "upper_usd": q(upper_tokens * r["embed"]), "upper_usd_batch": q(upper_tokens * r["embed_batch"]), "upper_usd_cohere_embed_v4": q(upper_tokens * r["embed_alt"])}
    h1 = [base["flow"][str(b)]["share"]["small_ai"] for b in (0.3, 0.7)]
    h2 = base["cluster"]["trap"]["rate"]
    h3 = D(costs["0.0"]["no_store"][LIGHT]["2"]["usd_per_request"]) / request_usd
    out.update({"cost": costs, "cost_worst_case": worst, "one_time_embedding": once,
                "hypotheses": {
                    "H1_bridge_keeps_small_ai_under_10pct": {"result": all(x < 0.10 for x in h1), "small_ai_share_bridge_30": h1[0], "small_ai_share_bridge_70": h1[1],
                                                             "small_ai_share_no_bridge": base["flow"]["0.0"]["share"]["small_ai"]},
                    "H2_trap_pairs_merged_20pct": {"result": h2 >= 0.20, "rate": h2, "pairs": base["cluster"]["trap"]["pairs"]},
                    "H3_term_cost_under_5pct_of_request": {"result": h3 < D("0.05"), "share_of_request": q(h3), "usd_per_request": costs["0.0"]["no_store"][LIGHT]["2"]["usd_per_request"]},
                }})
    ph = HERE / "posthoc.json"
    if ph.exists():                                    # post-hoc, not used for the verdicts
        out["posthoc_perfect_clusters"] = {k: {str(x): flow(items, c["terms"], x) for x in BRIDGE}
                                           for k, c in json.loads(ph.read_text(encoding="utf-8"))["configs"].items()}
    pg = HERE / "pg_measurement.json"
    if pg.exists():
        out["pgvector"] = json.loads(pg.read_text(encoding="utf-8"))
    return out


if __name__ == "__main__":
    emit(evaluate(json.loads((HERE / "measurement.json").read_text(encoding="utf-8"))))
