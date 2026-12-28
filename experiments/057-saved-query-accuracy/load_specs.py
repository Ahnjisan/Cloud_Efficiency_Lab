"""Experiment 057, stage 0 step 2: run the PoC's own batch loader on the sampled specs only.

  python -B load_specs.py <folder that holds the PoC checkout under the name Rec> [spec_id ...]

No PoC file is changed. Two things are replaced while it runs: the LLM client (Haiku 5.5 through llm.py) and the input lists, cut down to
the requested specs. Pairs already in the graph are skipped by the PoC itself, so running it again only retries what is missing.
"""
from pathlib import Path
import json
import os
import sys
import types

import llm

HERE = Path(__file__).resolve().parent
os.environ.update(NEO4J_URI="bolt://127.0.0.1:57687", NEO4J_USERNAME="neo4j", NEO4J_PASSWORD="unused-auth-is-off")


def main(folder, wanted):
    sample = json.loads((HERE / "sample.json").read_text(encoding="utf-8"))
    ids = wanted or [s["spec_id"] for s in sample["specs"] + sample["pilot"]]
    sys.path.insert(0, folder)
    sys.modules["langchain_openai"] = types.SimpleNamespace(ChatOpenAI=lambda **kw: llm.Haiku("load"))
    from Rec.load.graph.code.utils import numerical_batch_loader as loader
    all_items, all_schemas = loader.load_items(), loader.load_schemas()
    if "--products-only" in ids:                                      # once, before several loaders run side by side
        from neo4j import GraphDatabase
        with GraphDatabase.driver(os.environ["NEO4J_URI"]) as d:
            print(loader.create_product_nodes(all_items, d))
        return
    for spec_id in ids:
        for p in all_items:
            p["raw"].setdefault("all_specs", p["raw"]["specs"])
            p["raw"]["specs"] = [s for s in p["raw"]["all_specs"] if s["spec_id"] == spec_id]
        loader.load_items = lambda: all_items
        loader.load_schemas = lambda: {src: [s for s in rows if f"{src}_{s['source_spec_id']}" == spec_id] for src, rows in all_schemas.items()}
        print(spec_id, json.dumps(loader.create_numerical_batch()), flush=True)


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    main(sys.argv[1], sys.argv[2:])
