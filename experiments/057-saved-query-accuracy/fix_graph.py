"""Experiment 057: the corrected graph on which the main verdict is measured. Runs inside the caller's transaction, so the loaded graph stays as it is.

The PoC loader leaves two gaps, both found in the pilot run:
1. every schema says that its relationships carry item_id (five also carry one more property), but the loader never stores relationship properties;
2. all products share one DummySpec node, so a query that does not compare item_id returns every product of the spec.
Here the declared relationship properties are filled in from the nodes, and each product gets its own copy of the DummySpec node.
Node values, labels and relationship types are not changed.
"""
# relationship property declared besides item_id -> where its value is stored on the start (a) or end (b) node
EXTRA = {("DigiKey_1779", "HAS_UNIT"): ("applies_to_element_id", "coalesce(b.applies_to_element_id, a.element_id)"),
         ("DigiKey_276", "HAS_RANGE"): ("range_index", "b.range_index"),
         ("DigiKey_276", "HAS_ENDPOINT"): ("endpoint_role", "b.endpoint_role"),
         ("TME_2411", "APPLIES_TO"): ("target_element_id", "b.element_id"),
         ("TME_366", "APPLIES_TO"): ("target_element_id", "b.value_id"),
         ("TME_404", "HAS_UNIT"): ("applies_to_element_id", "a.element_id")}
SPEC = "(x:DummySpec {spec_source: $source, spec_id: $id})"
DETAILS = f"MATCH {SPEC}-[]->(top) MATCH (top)-[*0..6]-(a) WHERE NOT a:DummySpec AND NOT a:Product AND a.item_id = top.item_id WITH DISTINCT a MATCH (a)-[r]->(b) "


def apply(tx, spec_ids):
    for spec_id in spec_ids:
        source, number = spec_id.split("_", 1)
        run = lambda q: tx.run(q, source=source, id=number).data()
        run(DETAILS + "SET r.item_id = b.item_id")
        for (sid, kind), (name, value) in EXTRA.items():
            if sid == spec_id:
                run(DETAILS + f"WITH a, r, b WHERE type(r) = '{kind}' SET r.{name} = {value}")
        kinds = [row["t"] for row in run(f"MATCH {SPEC}-[r]->() RETURN DISTINCT type(r) AS t")]
        run(f"MATCH (p:Product)-[old:HAS_SPEC]->{SPEC} CREATE (own:DummySpec) SET own = properties(x), own.copy_of = p.itemKey "
            "CREATE (p)-[:HAS_SPEC {item_id: p.itemKey}]->(own) DELETE old")
        for kind in kinds:
            run(f"MATCH {SPEC}-[old:`{kind}`]->(v) WHERE x.copy_of IS NULL MATCH (own:DummySpec {{spec_source: $source, spec_id: $id, copy_of: v.item_id}}) "
                f"CREATE (own)-[:`{kind}` {{item_id: v.item_id}}]->(v) DELETE old")
        run(f"MATCH {SPEC} WHERE x.copy_of IS NULL DELETE x")            # fails if anything is still attached
        run(f"MATCH {SPEC} REMOVE x.copy_of")


def problems(tx, spec_ids):
    """Empty when every relationship has its declared properties and no product reaches a value of another product."""
    found = []
    for spec_id in spec_ids:
        source, number = spec_id.split("_", 1)
        one = lambda q: tx.run(q, source=source, id=number).single()[0]
        if one(f"MATCH (p:Product)-[:HAS_SPEC]->{SPEC}-[]->(v) WHERE v.item_id <> p.itemKey RETURN count(*)"):
            found.append((spec_id, "value of another product"))
        if one(f"MATCH {SPEC} WITH x, COUNT {{ (:Product)-[:HAS_SPEC]->(x) }} AS n WHERE n <> 1 RETURN count(*)"):
            found.append((spec_id, "shared or unused spec node"))
        if one(f"MATCH (:Product)-[h:HAS_SPEC]->{SPEC}-[r]->() WHERE h.item_id IS NULL OR r.item_id IS NULL RETURN count(*)") or one(DETAILS + "WITH r WHERE r.item_id IS NULL RETURN count(*)"):
            found.append((spec_id, "relationship without item_id"))
        for (sid, kind), (name, _) in EXTRA.items():
            if sid == spec_id and one(DETAILS + f"WITH r WHERE type(r) = '{kind}' AND r.{name} IS NULL RETURN count(*)"):
                found.append((spec_id, f"{kind} without {name}"))
    return found


if __name__ == "__main__":
    # python -B fix_graph.py <bolt url>   (run it on a copy of the loaded graph)
    import json
    import sys
    from pathlib import Path

    import neo4j
    sample = json.loads((Path(__file__).resolve().parent / "sample.json").read_text(encoding="utf-8"))
    ok = json.loads((Path(__file__).resolve().parent / "load_check.json").read_text(encoding="utf-8"))["specs"]
    ids = [s["spec_id"] for s in sample["specs"] if ok[s["spec_id"]]["ok"]] + [s["spec_id"] for s in sample["pilot"]]
    with neo4j.GraphDatabase.driver(sys.argv[1]) as driver, driver.session() as session:
        def work(tx):
            apply(tx, ids)
            return problems(tx, ids)
        print(len(ids), "specs, problems:", session.execute_write(work))
