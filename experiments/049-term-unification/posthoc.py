"""Experiment 049 post-hoc analysis (NOT used for the hypothesis verdicts): link the internal terms again with perfect clusters.

Every expression is put in the cluster of its truth concept, so what remains is the embedding itself and the bridge rule.
  <raw>/venv/Scripts/python.exe -I -B posthoc.py > posthoc.json
Reads the vectors measure.py saved outside the repository.
"""
from pathlib import Path
import json
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import numpy as np   # noqa: E402

import measure as M  # noqa: E402
import terms as T    # noqa: E402


def main():
    sys.stdout.reconfigure(encoding="utf-8")
    expr, rows = T.build()
    dic = M.dictionary(expr, rows)
    items = T.internal_terms()
    bridge = T.bridges(rows)
    ids = {c: i for i, c in enumerate(sorted(set(dic["concept"])))}
    cluster_of = [ids[c] for c in dic["concept"]]
    maj = {i: c for c, i in ids.items()}
    measured = json.loads((HERE / "measurement.json").read_text(encoding="utf-8"))
    out = {"note": "perfect clusters (truth concept = cluster); thresholds are the measured 'mid' thresholds", "configs": {}}
    for name in M.MODELS:
        for mode in M.MODES:
            x = np.load(M.RAW / "vectors" / f"{name}_{mode}_expr.npy")
            q = np.load(M.RAW / "vectors" / f"{name}_{mode}_terms.npy")
            th = measured["configs"][f"{name}|{mode}|mid"]["threshold"]
            out["configs"][f"{name}|{mode}"] = {"threshold": th, "terms": M.link(q, x, cluster_of, maj, th, dic, items, bridge)}
    print(json.dumps(out, ensure_ascii=False, separators=(",", ":")))


if __name__ == "__main__":
    main()
