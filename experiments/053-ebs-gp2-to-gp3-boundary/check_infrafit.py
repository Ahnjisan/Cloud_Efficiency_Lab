"""Cross-check experiment 053 amounts against InfraFit cost/ec2_ebs.py.

Run with the InfraFit virtualenv (needs pydantic):
    ..\\..\\..\\InfraFit\\.venv\\Scripts\\python.exe -B check_infrafit.py > infrafit_check.json
"""
from decimal import Decimal as D
from pathlib import Path
import json
import sys

HERE = Path(__file__).resolve().parent
INFRAFIT = HERE.parents[2] / "InfraFit"
SNAPSHOT = INFRAFIT / "data" / "pricing" / "ec2-ebs-ondemand-apn2-2026-11-11.json"
sys.path.insert(0, str(INFRAFIT / "src"))
sys.path.insert(0, str(HERE))

from infrafit.cost.ec2_ebs import ebs_monthly  # noqa: E402
from infrafit.models.pricing import PricingSnapshot  # noqa: E402
import calculate as c  # noqa: E402


def main():
    snap = PricingSnapshot.model_validate_json(SNAPSHOT.read_text(encoding="utf-8"))
    out = []
    for case in c.load_fixture()["cases"]:
        d = c.decide(case["size_gib"], case.get("observed_peak_iops"), case.get("observed_peak_mibps"))
        gp2 = ebs_monthly(snap, "gp2", case["size_gib"]).amount
        gp3 = ebs_monthly(snap, "gp3", case["size_gib"], d["gp3_iops"], d["gp3_mibps"]).amount
        out.append({"id": case["id"], "infrafit_gp2_usd": str(gp2), "infrafit_gp3_usd": str(gp3),
                    "lab_gp2_usd": str(d["gp2_usd"]), "lab_gp3_usd": str(d["gp3_usd"]),
                    "gp2_equal": D(gp2) == d["gp2_usd"], "gp3_equal": D(gp3) == d["gp3_usd"],
                    "decision": d["decision"], "expected_decision": case["expected_decision"]})
    sys.stdout.reconfigure(encoding="utf-8")
    print(json.dumps({"snapshot": snap.snapshot_id, "all_equal": all(r["gp2_equal"] and r["gp3_equal"] for r in out),
                      "decisions_match": all(r["decision"] == r["expected_decision"] for r in out), "cases": out}, indent=1, ensure_ascii=False))


if __name__ == "__main__":
    main()
