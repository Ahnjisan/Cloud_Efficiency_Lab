"""Experiment 049: cost of term handling per request and of embedding the directory once (standard library only).

The stage shares and token counts come from inputs.json. They were measured in the accuracy part of this
experiment, whose code and raw results are no longer in the repository.

  py -3 -B calculate.py > result.json
"""
from decimal import Decimal as D
from pathlib import Path
import json
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "scenarios"))
from pricebook import PriceBook, emit  # noqa: E402
from procurement_agent import LIGHT, REQUESTS_PER_DAY, WORKDAYS, model_rates, simulate  # noqa: E402

RATES = json.loads((HERE / "rates.json").read_text(encoding="utf-8"))
INPUTS = json.loads((HERE / "inputs.json").read_text(encoding="utf-8"))
BRIDGE = ("0.0", "0.3", "0.7")
TERMS_PER_REQUEST = (2, 1, 3)
NEW_TERM_SHARE = (D("0.05"), D("0.01"), D("0.20"))
AI_IN, AI_OUT = 750, 80                      # assumed tokens of one stage-4 call
REGISTRY = (100_000, 200_000)
M = D(10 ** 6)


def q(x, places="0.0001"):
    return str(D(x).quantize(D(places)))


def rates():
    pb = PriceBook()
    light = model_rates()[LIGHT]
    k = D(1000)
    return {"embed": D(RATES["titan_text_embeddings_v2"]["on_demand_usd_per_1m_tokens"]) / M,
            "embed_batch": D(RATES["titan_text_embeddings_v2"]["batch_usd_per_1m_tokens"]) / M,
            "embed_alt": D(RATES["cohere_embed_v4"]["on_demand_usd_per_1m_tokens"]) / M,
            "ai": {LIGHT: (light["in"], light["out"]),
                   "Nova Micro": (pb.rate("AmazonBedrock", "APN2-NovaMicro-input-tokens") / k, pb.rate("AmazonBedrock", "APN2-NovaMicro-output-tokens") / k)}}


def cost(share, r, term_tokens, model=LIGHT, terms=2, new_share=None):
    """USD per request. Stages 1-2 are free; every other term is embedded once; small-AI terms add one call."""
    embed = (1 - D(str(share["exact"])) - D(str(share["normalize"]))) * D(str(term_tokens)) * r["embed"]
    i, o = r["ai"][model]
    ai = D(str(share["small_ai"])) * (AI_IN * i + AI_OUT * o)
    per_request = terms * (embed + ai) * (new_share if new_share is not None else 1)
    return {"usd_per_request": str(per_request.quantize(D("0.00000001"))), "embedding_part": str((terms * embed).quantize(D("0.00000001"))),
            "monthly_usd": {str(n): q(per_request * n * WORKDAYS, "0.01") for n in REQUESTS_PER_DAY}}


def evaluate():
    stats = INPUTS["synthetic_data"]
    shares = INPUTS["stage_share_by_bridge"]
    r = rates()
    request_usd = simulate("tree", 50, "summary").total()
    tt = stats["tokens_per_internal_term"]
    costs = {}
    for b in BRIDGE:
        costs[b] = {"no_store": {model: {str(n): cost(shares[b], r, tt, model, n) for n in TERMS_PER_REQUEST} for model in r["ai"]},
                    "store_confirmed": {str(s): cost(shares[b], r, tt, LIGHT, 2, s) for s in NEW_TERM_SHARE}}
    worst = {"terms_per_request": 3, "all_terms_reach_small_ai_usd": str((3 * (D(str(tt)) * r["embed"] + AI_IN * r["ai"][LIGHT][0] + AI_OUT * r["ai"][LIGHT][1])).quantize(D("0.00000001")))}
    worst["share_of_request"] = q(D(worst["all_terms_reach_small_ai_usd"]) / request_usd)
    once = {}
    for v in REGISTRY:
        upper_tokens = D(v) * D(str(stats["pieces_per_vendor"])) * D(str(stats["tokens_per_piece"]))
        lower_tokens = D(stats["expressions"]) * D(str(stats["tokens_per_expression"]))
        once[str(v)] = {"lower_distinct_expressions": stats["expressions"], "lower_tokens": int(lower_tokens), "lower_usd": str((lower_tokens * r["embed"]).quantize(D("0.000001"))),
                        "upper_pieces_no_dedup": int(D(v) * D(str(stats["pieces_per_vendor"]))), "upper_tokens": int(upper_tokens),
                        "upper_usd": q(upper_tokens * r["embed"]), "upper_usd_batch": q(upper_tokens * r["embed_batch"]), "upper_usd_cohere_embed_v4": q(upper_tokens * r["embed_alt"])}
    h3 = D(costs["0.0"]["no_store"][LIGHT]["2"]["usd_per_request"]) / request_usd
    out = {"inputs": INPUTS,
           "rates": {"titan_text_embeddings_v2_usd_per_1m": RATES["titan_text_embeddings_v2"], "cohere_embed_v4_usd_per_1m": RATES["cohere_embed_v4"],
                     "small_ai_usd_per_token": {k: [str(a), str(b)] for k, (a, b) in r["ai"].items()}, "small_ai_call_tokens": {"input": AI_IN, "output": AI_OUT},
                     "small_ai_call_usd": {k: str((AI_IN * a + AI_OUT * b).quantize(D("0.00000001"))) for k, (a, b) in r["ai"].items()}},
           "request_llm_usd_043": str(request_usd), "cost": costs, "cost_worst_case": worst, "one_time_embedding": once,
           "hypotheses": {"H3_term_cost_under_5pct_of_request": {"result": h3 < D("0.05"), "share_of_request": q(h3),
                                                                 "usd_per_request": costs["0.0"]["no_store"][LIGHT]["2"]["usd_per_request"]}}}
    pg = HERE / "pg_measurement.json"
    if pg.exists():
        out["pgvector"] = json.loads(pg.read_text(encoding="utf-8"))
    return out


if __name__ == "__main__":
    emit(evaluate())
