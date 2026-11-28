"""Experiment 045: monthly cost of vendor vector search + log search on five storage options (cost only)."""
from decimal import Decimal as D
from pathlib import Path
import json
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scenarios"))
from pricebook import PriceBook, emit, money  # noqa: E402

MANUAL = json.loads((Path(__file__).resolve().parents[1] / "scenarios" / "procurement-agent-rates.json").read_text(encoding="utf-8"))
H = D(730)
GIB = D(1024 ** 3)
VENDORS = (10_000, 100_000)
LOG_GB_DAY = (1, 5, 20)
RETENTION = (7, 30, 90)
LABOR = (D(0), D(MANUAL["assumed"]["ops_labor_usd_per_hour"]["value"]), D(60))
CHUNKS, DIM, HNSW = 5, 1024, D("1.5")
EBS_HEADROOM = D("1.25")
OPS_HOURS = {"A": D(0), "B": D(4), "C": D(6), "D1": D(1), "D2": D(1), "E1": D(0), "E2": D(0)}
RAM_GIB = {"db.t4g.medium": 4, "db.m7g.large": 8}
LABEL = {"A": "pgvector + CloudWatch Logs", "B": "Elasticsearch on EC2 x1", "C": "Elasticsearch on EC2 x3", "D1": "OpenSearch managed x1",
         "D2": "OpenSearch managed x2", "E1": "OpenSearch Serverless dev (2 OCU)", "E2": "OpenSearch Serverless HA (4 OCU)"}


def rates():
    pb = PriceBook()
    rds = dict(databaseEngine="PostgreSQL", deploymentOption="Single-AZ")
    return {"ec2": pb.rate("AmazonEC2", "APN2-BoxUsage:m7g.large"), "ebs": pb.rate("AmazonEC2", "APN2-EBS:VolumeUsage.gp3"),
            "s3": pb.rate("AmazonS3", "APN2-TimedStorage-ByteHrs"), "os": pb.rate("AmazonES", "APN2-ESInstance:m7g.large"),
            "os_gp3": pb.rate("AmazonES", "APN2-ES:GP3-Storage"), "ocu": pb.rate("AmazonES", "APN2-SearchOCU"),
            "os_managed_storage": pb.rate("AmazonES", "APN2-ES:Managed-Storage"),
            "rds_small": pb.rate("AmazonRDS", "APN2-InstanceUsage:db.t4g.medium", **rds),
            "rds_large": pb.rate("AmazonRDS", "APN2-InstanceUsage:db.m7g.large", **rds), "rds_gp3": pb.rate("AmazonRDS", "APN2-RDS:GP3-Storage", **rds),
            "cwl_ingest": pb.rate("AmazonCloudWatch", "APN2-DataProcessing-Bytes"), "cwl_store": pb.rate("AmazonCloudWatch", "APN2-TimedStorage-ByteHrs")}


def vector_gb(vendors):
    return D(vendors * CHUNKS * DIM * 4) * HNSW / GIB


def costs(r, vendors, gb_day, days, labor):
    """Monthly USD by option, split into fixed / storage / usage / ops."""
    vec, logs, ingest = vector_gb(vendors), D(gb_day * days), D(gb_day * 30)
    data = vec + logs
    upgrade = (r["rds_large"] - r["rds_small"]) * H if vec > D(RAM_GIB["db.t4g.medium"]) / 2 else D(0)
    out = {
        "A": {"fixed": upgrade, "storage": vec * r["rds_gp3"] + logs * r["cwl_store"], "usage": ingest * r["cwl_ingest"]},
        "B": {"fixed": r["ec2"] * H, "storage": data * EBS_HEADROOM * r["ebs"] + data * r["s3"], "usage": D(0)},
        "C": {"fixed": 3 * r["ec2"] * H, "storage": data * 2 * EBS_HEADROOM * r["ebs"] + data * r["s3"], "usage": D(0)},
        "D1": {"fixed": r["os"] * H, "storage": data * EBS_HEADROOM * r["os_gp3"], "usage": D(0)},
        "D2": {"fixed": 2 * r["os"] * H, "storage": data * 2 * EBS_HEADROOM * r["os_gp3"], "usage": D(0)},
        "E1": {"fixed": 2 * r["ocu"] * H, "storage": data * r["os_managed_storage"], "usage": D(0)},
        "E2": {"fixed": 4 * r["ocu"] * H, "storage": data * r["os_managed_storage"], "usage": D(0)},
    }
    for k, v in out.items():
        v["ops"] = OPS_HOURS[k] * labor
        v["total"] = v["fixed"] + v["storage"] + v["usage"] + v["ops"]
    return out


def breakeven_log_gb_day(r, vendors, days, labor, a="A", b="B"):
    """Daily log GB at which option b becomes cheaper than a (linear in gb_day); 0 if b is cheaper from the start, None if never."""
    c0, c1 = costs(r, vendors, 0, days, labor), costs(r, vendors, 1, days, labor)
    slope = (c1[a]["total"] - c0[a]["total"]) - (c1[b]["total"] - c0[b]["total"])
    gap = c0[b]["total"] - c0[a]["total"]
    if gap <= 0:
        return D(0)                # b is already cheaper with no logs
    if slope <= 0:
        return None
    return gap / slope


def evaluate():
    r = rates()
    grid = []
    for v in VENDORS:
        for g in LOG_GB_DAY:
            for d in RETENTION:
                for lab in LABOR:
                    c = costs(r, v, g, d, lab)
                    order = sorted(c, key=lambda k: c[k]["total"])
                    grid.append({"vendors": v, "log_gb_day": g, "retention_days": d, "labor_usd_hour": str(lab), "vector_gb": str(vector_gb(v).quantize(D("0.01"))),
                                 "log_gb_stored": g * d, "cheapest": order[0], "most_expensive": order[-1], "rank": order,
                                 "usd": {k: {p: money(x) for p, x in val.items()} for k, val in c.items()}})
    base = [g for g in grid if g["labor_usd_hour"] == "30"]
    be = [{"vendors": v, "retention_days": d, "labor_usd_hour": str(lab), "from": a, "to": b,
           "log_gb_day": None if (x := breakeven_log_gb_day(r, v, d, lab, a, b)) is None else str(x.quantize(D("0.01")))}
          for v in VENDORS for d in RETENTION for lab in LABOR for a, b in (("A", "B"), ("A", "D1"), ("A", "E1"), ("B", "E1"))]
    h1 = next(g for g in base if g["vendors"] == 10_000 and g["log_gb_day"] == 1 and g["retention_days"] == 30)
    h2 = [g for g in base if D(g["usd"]["B"]["total"]) >= D(g["usd"]["D1"]["total"])]
    h3 = [g for g in base if g["most_expensive"] != "E2"]
    return {
        "assumptions": {"chunks_per_vendor": CHUNKS, "dim": DIM, "hnsw_factor": str(HNSW), "ebs_headroom": str(EBS_HEADROOM), "ops_hours_month": {k: str(v) for k, v in OPS_HOURS.items()},
                        "hours_month": 730, "log_ingest_days": 30, "pgvector_memory_rule": "index <= 50% of instance RAM, else db.t4g.medium -> db.m7g.large",
                        "serverless": "minimum OCU only; vector and time-series collections do not share OCU", "labels": LABEL},
        "rates": {k: str(v) for k, v in r.items()}, "grid": grid, "breakeven": be,
        "hypotheses": {
            "H1_pgvector_cheapest_at_small": {"result": h1["cheapest"] == "A", "cheapest": h1["cheapest"], "usd": {k: v["total"] for k, v in h1["usd"].items()}},
            "H2_ec2_single_cheaper_than_managed_single": {"result": not h2, "violations": len(h2), "combinations": len(base),
                                                          "example": {k: base[0]["usd"][k] for k in ("B", "D1")}},
            "H3_serverless_ha_always_most_expensive": {"result": not h3, "violations": len(h3), "combinations": len(base),
                                                       "other_most_expensive": sorted({g["most_expensive"] for g in h3})},
        },
    }


if __name__ == "__main__":
    emit(evaluate())
