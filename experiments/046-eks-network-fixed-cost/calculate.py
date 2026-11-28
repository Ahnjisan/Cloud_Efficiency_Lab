"""Experiment 046: NAT vs VPC endpoints, 1 vs 2 AZ, On-Demand vs Spot mix for an EKS-hosted procurement agent."""
from decimal import Decimal as D
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scenarios"))
from procurement_agent import BASE_TURNS, MANUAL, WORKDAYS, emit, money, simulate  # noqa: E402
from pricebook import PriceBook  # noqa: E402

H = D(730)
GB = D(1024 ** 3)
TIERS = {"small": {"requests_per_day": 50, "ecr": 20, "logs": 30, "s3": 10},
         "medium": {"requests_per_day": 200, "ecr": 60, "logs": 150, "s3": 50},
         "large": {"requests_per_day": 1000, "ecr": 200, "logs": 600, "s3": 200}}
SMALL_API_GB, INTERNET_GB = D(1), D(10)          # SQS + Secrets Manager; ERP API + external collection
ECR_LAYER_SHARE = D("0.95")
NODES, SPOT_NODES = 3, 2
SPOT = [D(MANUAL["assumed"]["spot_discount"]["value"])] + [D(x) for x in MANUAL["assumed"]["spot_discount"]["range"]]
CONFIGS = {"A": [], "B": [], "C": ["bedrock", "sqs", "ecr_api", "ecr_dkr", "secrets"],
           "D": ["bedrock", "sqs", "ecr_api", "ecr_dkr", "secrets", "logs"]}


def rates():
    pb = PriceBook()
    rds = dict(databaseEngine="PostgreSQL")
    return {"nat_h": pb.rate("AmazonEC2", "APN2-NatGateway-Hours"), "nat_gb": pb.rate("AmazonEC2", "APN2-NatGateway-Bytes"),
            "ep_h": pb.rate("AmazonVPC", "APN2-VpcEndpoint-Hours"), "ep_gb": pb.rate("AmazonVPC", "APN2-VpcEndpoint-Bytes"),
            "ipv4_h": pb.rate("AmazonVPC", "APN2-PublicIPv4:InUseAddress"), "eks_h": pb.rate("AmazonEKS", "APN2-AmazonEKS-Hours:perCluster"),
            "node_h": pb.rate("AmazonEC2", "APN2-BoxUsage:m7g.large"),
            "rds_h": pb.rate("AmazonRDS", "APN2-InstanceUsage:db.t4g.medium", deploymentOption="Single-AZ", **rds),
            "rds_maz_h": pb.rate("AmazonRDS", "APN2-Multi-AZUsage:db.t4g.medium", deploymentOption="Multi-AZ", **rds),
            "redis_h": pb.rate("AmazonElastiCache", "APN2-NodeUsage:cache.t4g.small", cacheEngine="Redis"),
            "cwl_ingest": pb.rate("AmazonCloudWatch", "APN2-DataProcessing-Bytes")}


def bedrock_gb(requests_per_day):
    per_request = simulate("tree", 50, "summary", turns=BASE_TURNS).bytes()
    return D(per_request) * requests_per_day * WORKDAYS / GB, per_request


def traffic(tier):
    t = TIERS[tier]
    b, per_request = bedrock_gb(t["requests_per_day"])
    return {"bedrock": b, "ecr_layers": D(t["ecr"]) * ECR_LAYER_SHARE, "ecr_api": D(t["ecr"]) * (1 - ECR_LAYER_SHARE), "logs": D(t["logs"]),
            "s3": D(t["s3"]), "small_api": SMALL_API_GB, "internet": INTERNET_GB}, per_request


def network(r, config, az, tr):
    """Monthly network cost of one config: NAT hours + public IPv4 + endpoint hours (fixed) and per-GB processing (variable)."""
    eps = CONFIGS[config]
    via_ep = D(0)
    via_nat = tr["internet"]
    via_gateway = D(0)
    for name, gb in (("bedrock", tr["bedrock"]), ("logs", tr["logs"]), ("ecr_api", tr["ecr_api"]), ("small_api", tr["small_api"])):
        key = {"small_api": "sqs"}.get(name, name)
        if key in eps:
            via_ep += gb
        else:
            via_nat += gb
    if config == "A":
        via_nat += tr["s3"] + tr["ecr_layers"]
    else:
        via_gateway += tr["s3"] + tr["ecr_layers"]
    fixed = az * H * (r["nat_h"] + r["ipv4_h"]) + len(eps) * az * H * r["ep_h"]
    variable = via_nat * r["nat_gb"] + via_ep * r["ep_gb"]
    return {"fixed": fixed, "variable": variable, "total": fixed + variable, "nat_gb": via_nat, "endpoint_gb": via_ep, "gateway_gb": via_gateway,
            "endpoints": len(eps)}


def platform(r, az, spot, discount):
    nodes = (NODES - SPOT_NODES) * r["node_h"] * H + SPOT_NODES * r["node_h"] * (1 - discount) * H if spot else NODES * r["node_h"] * H
    return {"eks_cluster": r["eks_h"] * H, "nodes": nodes, "rds": (r["rds_maz_h"] if az == 2 else r["rds_h"]) * H, "redis": az * r["redis_h"] * H}


def breakeven_gb(r, endpoints, az):
    return D(endpoints) * az * H * r["ep_h"] / (r["nat_gb"] - r["ep_gb"])


def evaluate():
    r = rates()
    q = lambda x: str(D(x).quantize(D("0.01")))
    grid, tr_out = [], {}
    for tier in TIERS:
        tr, per_request = traffic(tier)
        tr_out[tier] = {**{k: q(v) for k, v in tr.items()}, "bedrock_bytes_per_request": per_request}
        for az in (1, 2):
            for cfg in CONFIGS:
                n = network(r, cfg, az, tr)
                for spot in (False, True):
                    p = platform(r, az, spot, SPOT[0])
                    logs = tr["logs"] * r["cwl_ingest"]
                    grid.append({"tier": tier, "az": az, "config": cfg, "spot_mix": spot, "network": {k: q(v) if isinstance(v, D) else v for k, v in n.items()},
                                 "platform": {k: money(v) for k, v in p.items()}, "logs_ingest_usd": money(logs),
                                 "fixed_usd": money(n["fixed"] + sum(p.values())), "variable_usd": money(n["variable"] + logs),
                                 "total_usd": money(n["total"] + sum(p.values()) + logs)})
    net = lambda tier, az, cfg: D(next(g for g in grid if g["tier"] == tier and g["az"] == az and g["config"] == cfg)["network"]["total"])
    best = {f"{t}|{az}": min(CONFIGS, key=lambda c: net(t, az, c)) for t in TIERS for az in (1, 2)}
    large_bedrock = D(tr_out["large"]["bedrock"])
    node_month = r["node_h"] * H
    spot_saving = {str(d): SPOT_NODES * node_month * d for d in SPOT}
    az_extra = {c: (H * (r["nat_h"] + r["ipv4_h"]) + len(CONFIGS[c]) * H * r["ep_h"]) for c in CONFIGS}
    service_be = {name: {"endpoints": n, "breakeven_gb": {str(az): q(breakeven_gb(r, n, az)) for az in (1, 2)},
                         "gb": {t: q(sum(D(tr_out[t][k]) for k in keys)) for t in TIERS}}
                  for name, n, keys in (("bedrock", 1, ("bedrock",)), ("logs", 1, ("logs",)), ("ecr_api_dkr", 2, ("ecr_api",)),
                                        ("sqs_secrets", 2, ("small_api",)))}
    requests_for_bedrock_be = {str(az): int(breakeven_gb(r, 1, az) * GB / D(tr_out["large"]["bedrock_bytes_per_request"]) / WORKDAYS) for az in (1, 2)}
    posthoc = {}
    for t in TIERS:
        for az in (1, 2):
            logs = D(tr_out[t]["logs"])
            add = logs > breakeven_gb(r, 1, az)
            cost = net(t, az, "B") + (az * H * r["ep_h"] - logs * (r["nat_gb"] - r["ep_gb"]) if add else 0)
            posthoc[f"{t}|{az}"] = {"logs_endpoint_added": add, "network_usd": q(cost), "config_B_usd": q(net(t, az, "B"))}
    return {
        "assumptions": {"tiers": TIERS, "ecr_layer_share_via_s3": str(ECR_LAYER_SHARE), "nodes": NODES, "spot_nodes": SPOT_NODES,
                        "spot_discount": [str(x) for x in SPOT], "hours_month": 730, "configs": CONFIGS},
        "rates": {k: str(v) for k, v in r.items()}, "traffic_gb": tr_out, "grid": grid, "cheapest_network_config": best,
        "service_breakeven": service_be, "requests_per_day_for_bedrock_breakeven": requests_for_bedrock_be,
        "posthoc_B_plus_logs_endpoint_when_above_breakeven": posthoc,
        "spot_saving_usd": {k: money(v) for k, v in spot_saving.items()}, "second_az_extra_network_fixed_usd": {k: money(v) for k, v in az_extra.items()},
        "hypotheses": {
            "H1_bedrock_below_breakeven_at_1000_per_day": {"result": large_bedrock < breakeven_gb(r, 1, 1), "bedrock_gb": q(large_bedrock),
                                                           "breakeven_gb_1az": q(breakeven_gb(r, 1, 1))},
            "H2_config_B_cheapest_everywhere": {"result": all(v == "B" for v in best.values()), "cheapest": best},
            "H3_spot_saving_exceeds_second_az_network_fixed_C": {"result": spot_saving[str(SPOT[0])] > az_extra["C"],
                                                                 "spot_saving": money(spot_saving[str(SPOT[0])]), "second_az_extra_C": money(az_extra["C"])},
        },
    }


if __name__ == "__main__":
    emit(evaluate())
