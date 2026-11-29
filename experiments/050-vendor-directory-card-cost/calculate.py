"""Experiment 050: monthly cost and waiting time of building the vendor directory (layer 0) and vendor cards (layer 1). Calculation only.

Document counts, sizes, pass rates and processing times are ASSUMPTIONS. Rates come from the 2026-11-15 Seoul snapshot and
049's rates.json. No AWS calls, no registry API calls.
  py -3 -B calculate.py > result.json
"""
from decimal import Decimal as D
from pathlib import Path
import heapq
import json
import math
import random
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "scenarios"))
from pricebook import PriceBook, emit, money  # noqa: E402
from procurement_agent import WORKDAYS, simulate  # noqa: E402

EMBED = json.loads((HERE.parent / "049-term-unification" / "rates.json").read_text(encoding="utf-8"))["titan_text_embeddings_v2"]
POD_START_S = json.loads((HERE.parent / "039-worker-scale-to-zero" / "result.json").read_text(encoding="utf-8"))["pod_start"]["cold_s"]
M = D(10 ** 6)
KB_PER_GB = D(1024 ** 2)
A = {  # assumptions (README, decided before running)
    "docs": 4, "doc_tokens": 1500, "doc_kb": 30, "pass": ("0.70", "0.80", "0.85", "0.60", "0.80"),
    "judge_prompt": 300, "judge_out": 50, "sum_prompt": 500, "sum_out": 400, "card_tokens": 400,
    "fetch_s": 2, "worker_concurrency": 10, "scale_down_tail_s": 600, "card_kb": 2, "vector_kb": D(1024 * 4) * D("1.5") / 1024, "directory_row_kb": 1,
    "cards_per_request": 40, "missing_share": "0.8", "vendor_build_median_s": 30, "vendor_build_sigma": 0.5, "node_boot_s": 120,
    "registry_page": 100, "registry_keywords": 500, "registry_overlap": "1.5", "weekly_change": "0.003",
}
SCOPES = {"category": 5000, "double": 10000, "all": None}
OUT_OF_SCOPE = {"category": D("0.10"), "double": D("0.03"), "all": D(0)}
PERIODS, CHANGE = (1, 3, 6), (D("0.1"), D("0.3"), D("0.5"))
METHODS = ("rule", "realtime", "batch")
MODELS = ("Claude Haiku 4.5", "Nova Micro")
DIRECTORY = (100_000, 200_000)
REQUESTS = (50, 200, 1000)
BASE = {"directory": 100_000, "scope": "category", "period": 1, "change": D("0.3"), "method": "batch", "model": "Claude Haiku 4.5", "requests": 200}
WAIT_SEED, WAIT_RUNS = 50, 10_000
DEV_QUOTA, OPS_QUOTA = 1000, 100_000


def rates():
    pb = PriceBook()
    k = D(1000)
    fm = lambda u: pb.rate("AmazonBedrockFoundationModels", f"APN2-MP:APN2_{u}-Units", model="Claude Haiku 4.5") / M
    nm = lambda u: pb.rate("AmazonBedrock", f"APN2-NovaMicro-{u}") / k
    return {"llm": {"Claude Haiku 4.5": {"realtime": (fm("InputTokenCount_Global"), fm("OutputTokenCount_Global")),
                                         "batch": (fm("InputTokenCount_Global_Batch"), fm("OutputTokenCount_Global_Batch"))},
                    "Nova Micro": {"realtime": (nm("input-tokens"), nm("output-tokens")), "batch": (nm("input-tokens-batch"), nm("output-tokens-batch"))}},
            "embed": {"realtime": D(EMBED["on_demand_usd_per_1m_tokens"]) / M, "batch": D(EMBED["batch_usd_per_1m_tokens"]) / M},
            "node_s": pb.rate("AmazonEC2", "APN2-BoxUsage:t4g.medium") / 3600, "s3_gb": pb.rate("AmazonS3", "APN2-TimedStorage-ByteHrs"),
            "rds_gb": pb.rate("AmazonRDS", "APN2-RDS:GP3-Storage", databaseEngine="PostgreSQL", deploymentOption="Single-AZ")}


def survivors(docs):
    """Documents left before stage 4, before stage 5 and after stage 5."""
    p = [D(x) for x in A["pass"]]
    before4 = D(docs) * p[0] * p[1] * p[2]
    return before4, before4 * p[3], before4 * p[3] * p[4]


def card(r, method="batch", model="Claude Haiku 4.5", docs=None, doc_tokens=None):
    """USD to build one card from scratch. `method` is how stages 4-5 run; the summary uses the model (batch unless method is realtime)."""
    docs, doc_tokens = docs or A["docs"], doc_tokens or A["doc_tokens"]
    b4, b5, left = survivors(docs)
    mode = "realtime" if method == "realtime" else "batch"
    i, o = r["llm"][model][mode]
    judge = D(0) if method == "rule" else (b4 + b5) * ((doc_tokens + A["judge_prompt"]) * i + A["judge_out"] * o)
    summary = (left * doc_tokens + A["sum_prompt"]) * i + A["sum_out"] * o
    embed = A["card_tokens"] * r["embed"][mode]
    compute = D(docs * A["fetch_s"]) / A["worker_concurrency"] * r["node_s"]
    return {"filter": judge, "summary": summary, "embedding": embed, "compute": compute, "total": judge + summary + embed + compute,
            "llm_input_tokens": (D(0) if method == "rule" else (b4 + b5) * (doc_tokens + A["judge_prompt"])) + left * doc_tokens + A["sum_prompt"]}


def refresh(r, change, **kw):
    """USD to refresh one card: every document is fetched again, only the changed share goes through stages 4-5, summary and embedding."""
    c = card(r, **kw)
    return c["compute"] + change * (c["filter"] + c["summary"] + c["embedding"])


def storage_per_card(r):
    return D(A["docs"] * A["doc_kb"]) / KB_PER_GB * r["s3_gb"] + (D(A["card_kb"]) + A["vector_kb"]) / KB_PER_GB * r["rds_gb"]


def monthly(r, directory, scope, period, change, method, model, requests, out_share=None, reuse=D(0), cards_per_request=None, docs=None, doc_tokens=None):
    n = directory if SCOPES[scope] is None else SCOPES[scope]
    kw = {"method": method, "model": model, "docs": docs, "doc_tokens": doc_tokens}
    c = card(r, **kw)
    per_refresh = refresh(r, change, **kw)
    runs = D(1) / period
    tail = runs * A["scale_down_tail_s"] * r["node_s"]
    store = n * storage_per_card(r) * (D(docs or A["docs"]) / A["docs"] if docs else 1) + D(directory * A["directory_row_kb"]) / KB_PER_GB * r["rds_gb"]
    share = OUT_OF_SCOPE[scope] if out_share is None else out_share
    month_requests = requests * WORKDAYS
    missing = D(cards_per_request or A["cards_per_request"]) * D(A["missing_share"])
    live = card(r, method="realtime", model=model, docs=docs, doc_tokens=doc_tokens)
    wait_node = (D(A["node_boot_s"]) + D(str(POD_START_S)) + D(math.ceil(missing / A["worker_concurrency"])) * A["vendor_build_median_s"] + A["scale_down_tail_s"]) * r["node_s"]
    on_demand = month_requests * share * (missing * (1 - reuse) * live["total"] + wait_node)
    parts = {"refresh_llm": n * runs * change * (c["filter"] + c["summary"]), "refresh_embedding": n * runs * change * c["embedding"],
             "collect_compute": n * runs * c["compute"] + tail, "storage": store, "out_of_scope_on_demand": on_demand}
    parts["total"] = sum(parts.values(), D(0))
    return {"cards": n, "per_refresh_per_card": per_refresh, "out_of_scope_requests": month_requests * share, "parts": parts, "initial_build": n * c["total"]}


def breakeven(r, period, change, method="batch", model="Claude Haiku 4.5"):
    pre = refresh(r, change, method=method, model=model) / period + storage_per_card(r)
    live = card(r, method="realtime", model=model)["total"]
    return {"prebuilt_usd_per_card_month": pre, "on_demand_usd_per_lookup": live, "lookups_per_month": pre / live,
            "lazy_reuse_share_of_cards_looked_up_per_period": refresh(r, change, method=method, model=model) / live}


def wait_times(concurrency, cold, node_boot=None, seed=WAIT_SEED, runs=WAIT_RUNS):
    """Extra wait (s) of an out-of-scope request: cold start + makespan of building the missing cards on `concurrency` slots."""
    rng = random.Random(seed)
    start = (A["node_boot_s"] if node_boot is None else node_boot) + POD_START_S if cold else 0.0
    out = []
    for _ in range(runs):
        missing = sum(rng.random() < float(A["missing_share"]) for _ in range(A["cards_per_request"]))
        slots = [0.0] * concurrency
        heapq.heapify(slots)
        for _ in range(missing):
            heapq.heappush(slots, heapq.heappop(slots) + rng.lognormvariate(math.log(A["vendor_build_median_s"]), A["vendor_build_sigma"]))
        out.append(start + max(slots))
    out.sort()
    pick = lambda p: round(out[min(len(out) - 1, int(round(p * (len(out) - 1))))], 1)
    return {"p50_s": pick(0.5), "p95_s": pick(0.95), "max_s": round(out[-1], 1), "mean_s": round(sum(out) / len(out), 1)}


def registry(vendors, keywords=None, overlap=None, weekly_change=None):
    keywords, overlap = keywords or A["registry_keywords"], D(overlap or A["registry_overlap"])
    full = math.ceil(D(vendors) * overlap / A["registry_page"]) + keywords
    delta = math.ceil(D(vendors) * D(weekly_change or A["weekly_change"]) * overlap / A["registry_page"]) + keywords
    return {"vendors": vendors, "keywords": keywords, "overlap": str(overlap), "full_calls": full, "full_days_dev_quota": math.ceil(full / DEV_QUOTA),
            "full_days_ops_quota": math.ceil(full / OPS_QUOTA), "weekly_calls_without_change_filter": full, "weekly_calls_with_change_filter": delta,
            "monthly_calls_without_change_filter": round(full * 52 / 12), "monthly_calls_with_change_filter": round(delta * 52 / 12),
            "weekly_within_dev_quota": full <= 7 * DEV_QUOTA}


def fmt(x, places="0.01"):
    if isinstance(x, dict):
        return {k: fmt(v, places) for k, v in x.items()}
    return money(x, places) if isinstance(x, D) else x


def evaluate():
    r = rates()
    request_usd = simulate("tree", 50, "summary").total()
    llm_month = {str(n): request_usd * n * WORKDAYS for n in REQUESTS}
    base = monthly(r, **BASE)
    grid = []
    for d in DIRECTORY:
        for s in SCOPES:
            for p in PERIODS:
                for c in CHANGE:
                    for m in METHODS:
                        x = monthly(r, d, s, p, c, m, BASE["model"], BASE["requests"])
                        grid.append({"directory": d, "scope": s, "cards": x["cards"], "period_months": p, "change": str(c), "method": m,
                                     "usd": fmt(x["parts"]), "initial_build_usd": money(x["initial_build"])})
    by_requests = {str(n): {s: fmt(monthly(r, **{**BASE, "scope": s, "requests": n})["parts"]) for s in SCOPES} for n in REQUESTS}
    cards = {m: {model: fmt({k: v for k, v in card(r, m, model).items()}, "0.000001") for model in MODELS} for m in METHODS}
    sens = {"docs": {str(d): fmt(monthly(r, **BASE, docs=d)["parts"]) for d in (2, 4, 8)},
            "doc_tokens": {str(t): fmt(monthly(r, **BASE, doc_tokens=t)["parts"]) for t in (500, 1500, 3000)},
            "out_of_scope_share": {str(s): fmt(monthly(r, **BASE, out_share=D(s))["parts"]) for s in ("0.05", "0.10", "0.20")},
            "cards_per_request": {str(n): fmt(monthly(r, **BASE, cards_per_request=n)["parts"]) for n in (30, 40, 50)},
            "on_demand_reuse": {str(u): fmt(monthly(r, **BASE, reuse=D(u))["parts"]) for u in ("0", "0.5")},
            "model": {m: {s: fmt(monthly(r, **{**BASE, "model": m, "scope": s})["parts"]) for s in SCOPES} for m in MODELS}}
    scoped, everything = base["parts"]["total"], monthly(r, **{**BASE, "scope": "all"})["parts"]["total"]
    be = {f"{p}m|{c}": fmt(breakeven(r, p, c), "0.000001") for p in PERIODS for c in CHANGE}
    lookups = {str(n): {s: str((D(n * WORKDAYS * A["cards_per_request"]) / (BASE["directory"] if SCOPES[s] is None else SCOPES[s])).quantize(D("0.01"))) for s in SCOPES} for n in REQUESTS}
    node_month = r["node_s"] * 3600 * 730
    reg = {str(v): registry(v) for v in DIRECTORY}
    reg_sens = [registry(v, k, o) for v in DIRECTORY for k in (200, 500, 2000) for o in ("1.2", "1.5", "2.5")]
    return {
        "assumptions": {k: (str(v) if isinstance(v, D) else v) for k, v in A.items()} | {"pod_start_s_from_039": POD_START_S, "scopes": SCOPES,
                                                                                         "out_of_scope_share": {k: str(v) for k, v in OUT_OF_SCOPE.items()}},
        "rates": {"llm_usd_per_1m": {m: {k: [str(a * M), str(b * M)] for k, (a, b) in v.items()} for m, v in r["llm"].items()},
                  "embedding_usd_per_1m": {k: str(v * M) for k, v in r["embed"].items()}, "t4g_medium_usd_hour": str((r["node_s"] * 3600).quantize(D("0.0001"))),
                  "s3_usd_gb_month": str(r["s3_gb"]), "rds_gp3_usd_gb_month": str(r["rds_gb"])},
        "documents": {"before_stage4": str(survivors(A["docs"])[0]), "before_stage5": str(survivors(A["docs"])[1]), "evidence": str(survivors(A["docs"])[2])},
        "card_usd": cards, "storage_usd_per_card_month": money(storage_per_card(r), "0.000001"),
        "baseline": {"config": {k: str(v) if isinstance(v, D) else v for k, v in BASE.items()}, "monthly_usd": fmt(base["parts"]), "initial_build_usd": money(base["initial_build"]),
                     "out_of_scope_requests": str(base["out_of_scope_requests"])},
        "request_llm_usd_month_043": fmt(llm_month), "grid": grid, "by_requests": by_requests, "sensitivity": sens,
        "breakeven": be, "card_lookups_per_card_month": lookups,
        "collect_worker": {"always_on_usd_month": money(node_month), "spot_60pct_always_on_usd_month": money(node_month * D("0.4")),
                           "scale_to_zero_usd_month_baseline": money(base["parts"]["collect_compute"], "0.0001"),
                           "scale_to_zero_usd_month_all_100k": money(monthly(r, **{**BASE, "scope": "all"})["parts"]["collect_compute"], "0.0001"),
                           "job_hours_per_refresh": {s: str((D((BASE["directory"] if SCOPES[s] is None else SCOPES[s]) * A["docs"] * A["fetch_s"]) / A["worker_concurrency"] / 3600).quantize(D("0.01"))) for s in SCOPES}},
        "wait": {"in_scope_extra_wait_s": 0,
                 "cold": {str(c): wait_times(c, True) for c in (5, 10, 20)}, "warm": {str(c): wait_times(c, False) for c in (5, 10, 20)},
                 "cold_node_boot": {str(b): wait_times(10, True, b) for b in (60, 120, 180)}},
        "registry": reg, "registry_sensitivity": reg_sens,
        "hypotheses": {
            "H1_baseline_under_10pct_of_request_llm": {"result": scoped < llm_month["200"] / 10, "monthly_usd": money(scoped), "request_llm_usd": money(llm_month["200"]),
                                                       "share": money(scoped / llm_month["200"], "0.0001")},
            "H2_scoped_plus_on_demand_cheaper_than_all": {"result": scoped < everything, "scoped_usd": money(scoped), "all_usd": money(everything)},
            "H3_weekly_full_recollect_within_dev_quota": {"result": all(v["weekly_within_dev_quota"] for v in reg.values()),
                                                          "weekly_calls": {k: v["full_calls"] for k, v in reg.items()}, "weekly_quota": 7 * DEV_QUOTA,
                                                          "sensitivity_cases_over_quota": sum(not v["weekly_within_dev_quota"] for v in reg_sens), "sensitivity_cases": len(reg_sens)},
        },
    }


if __name__ == "__main__":
    emit(evaluate())
