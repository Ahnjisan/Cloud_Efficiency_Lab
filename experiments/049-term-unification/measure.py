"""Experiment 049 measurement: embed the synthetic expressions with local public models, build concept clusters, link internal terms.

Needs the environment outside the repository (see README): run with that interpreter in isolated mode.
  <raw>/venv/Scripts/python.exe -I -B measure.py > measurement.json
Model files, the virtual environment and the raw vectors stay in ~/Documents/cloud-efficiency-raw/049. No AWS calls, no network.
"""
from pathlib import Path
import collections
import hashlib
import json
import os
import platform
import sys
import time

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import numpy as np            # noqa: E402
import onnxruntime as ort     # noqa: E402
from tokenizers import Tokenizer  # noqa: E402

import terms as T             # noqa: E402

RAW = Path.home() / "Documents" / "cloud-efficiency-raw" / "049"
MODELS = {  # prefix and pooling follow each model card
    "e5-small": {"repo": "intfloat/multilingual-e5-small", "prefix": "query: ", "pool": "mean"},
    "e5-base": {"repo": "intfloat/multilingual-e5-base", "prefix": "query: ", "pool": "mean"},
    "bge-m3": {"repo": "BAAI/bge-m3", "prefix": "", "pool": "cls"},
}
MODES = {"word": "{t}", "sentence": "제조업 공정·재질·품목 용어: {t}"}
LEVELS = {"loose": 25, "mid": 50, "strict": 75}
MUTUAL_K, CONFIRM_K, CANDIDATES = 3, 3, 5


def sha256(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for block in iter(lambda: f.read(1 << 22), b""):
            h.update(block)
    return h.hexdigest()


class Embedder:
    def __init__(self, name):
        d = RAW / "models" / name
        self.cfg = MODELS[name]
        self.tok = Tokenizer.from_file(str(d / "tokenizer.json"))
        self.tok.enable_padding(pad_id=self.tok.token_to_id("<pad>"), pad_token="<pad>")
        self.tok.enable_truncation(max_length=64)
        self.sess = ort.InferenceSession(str(d / "model.onnx"), providers=["CPUExecutionProvider"])
        self.inputs = [i.name for i in self.sess.get_inputs()]
        self.outputs = [o.name for o in self.sess.get_outputs()]
        data = d / "model.onnx_data"
        self.info = {"repo": self.cfg["repo"], "prefix": self.cfg["prefix"], "pooling": self.cfg["pool"], "onnx_inputs": self.inputs, "onnx_outputs": self.outputs,
                     "weights_sha256": sha256(data if data.exists() else d / "model.onnx"),
                     "weights_bytes": (data if data.exists() else d / "model.onnx").stat().st_size}

    def __call__(self, texts, batch=64):
        out = []
        for i in range(0, len(texts), batch):
            enc = self.tok.encode_batch([self.cfg["prefix"] + t for t in texts[i:i + batch]])
            ids = np.array([e.ids for e in enc], dtype=np.int64)
            mask = np.array([e.attention_mask for e in enc], dtype=np.int64)
            feed = {"input_ids": ids, "attention_mask": mask}
            if "token_type_ids" in self.inputs:
                feed["token_type_ids"] = np.zeros_like(ids)
            h = self.sess.run([self.outputs[0]], feed)[0]
            if h.ndim == 3:
                h = h[:, 0] if self.cfg["pool"] == "cls" else (h * mask[..., None]).sum(1) / mask.sum(1, keepdims=True)
            out.append(h / np.linalg.norm(h, axis=1, keepdims=True))
        return np.vstack(out).astype(np.float32)


def dictionary(expr, rows):
    """Web-expression dictionary from the vendor phrases: raw set, key -> surface form, key -> truth concept, vendor -> keys."""
    truth = T.truth_by_key(expr)
    raw = collections.Counter()
    vendor_keys = []
    for r in rows:
        pieces = T.split_phrase(r["phrase"])
        raw.update(pieces)
        vendor_keys.append(sorted({T.normalize(p) for p in pieces}))
    by_key = {}
    for p, n in raw.items():
        by_key.setdefault(T.normalize(p), []).append((-n, p))
    keys = sorted(by_key)
    return {"raw": set(raw), "keys": keys, "surface": [sorted(by_key[k])[0][1] for k in keys], "concept": [truth[k] for k in keys], "vendor_keys": vendor_keys}


def clusters(sim, top, threshold):
    """Connected components of the graph: i-j linked when each is in the other's top MUTUAL_K and similarity >= threshold."""
    n = len(sim)
    parent = list(range(n))

    def find(a):
        while parent[a] != a:
            parent[a] = parent[parent[a]]
            a = parent[a]
        return a
    near = [set(row) for row in top]
    for i in range(n):
        for j in top[i]:
            if i in near[j] and sim[i, j] >= threshold:
                parent[find(i)] = find(int(j))
    return [find(i) for i in range(n)]


def majority(cluster_of, concept):
    """Cluster id -> its most common truth concept (ties: alphabetical)."""
    count = collections.defaultdict(collections.Counter)
    for c, t in zip(cluster_of, concept):
        count[c][t] += 1
    return {c: sorted(k.items(), key=lambda kv: (-kv[1], kv[0]))[0][0] for c, k in count.items()}, count


def cluster_metrics(cluster_of, concept, maj, count):
    n = len(concept)
    members = collections.Counter(cluster_of)
    in_vocab = [i for i in range(n) if not concept[i].startswith("oov:")]
    per_concept = collections.defaultdict(set)
    for i in in_vocab:
        per_concept[concept[i]].add(cluster_of[i])

    def trap(pairs):
        out, mixed_all, total_all = {}, 0, 0
        for a, b in pairs:
            idx = [i for i in range(n) if concept[i] in (a, b)]
            mixed = sum(1 for i in idx if count[cluster_of[i]][a] and count[cluster_of[i]][b])
            out[f"{a}|{b}"] = {"expressions": len(idx), "mixed": mixed}
            mixed_all, total_all = mixed_all + mixed, total_all + len(idx)
        return {"pairs": out, "expressions": total_all, "mixed": mixed_all, "rate": round(mixed_all / total_all, 4)}
    oov = [i for i in range(n) if concept[i].startswith("oov:")]
    return {"expressions": n, "clusters": len(members), "singleton_share": round(sum(1 for i in range(n) if members[cluster_of[i]] == 1) / n, 4),
            "largest_cluster": max(members.values()), "purity": round(sum(1 for i in range(n) if maj[cluster_of[i]] == concept[i]) / n, 4),
            "purity_in_vocab": round(sum(1 for i in in_vocab if maj[cluster_of[i]] == concept[i]) / len(in_vocab), 4),
            "clusters_per_concept": round(sum(len(v) for v in per_concept.values()) / len(per_concept), 2),
            "oov_absorbed_share": round(sum(1 for i in oov if not maj[cluster_of[i]].startswith("oov:")) / len(oov), 4),
            "trap": trap(T.TRAP_PAIRS), "extra_trap": trap(T.EXTRA_TRAP_PAIRS)}


def link(term_vecs, x, cluster_of, maj, threshold, dic, items, bridge):
    key_index = {k: i for i, k in enumerate(dic["keys"])}
    sims = term_vecs @ x.T
    out = []
    for t, row, br in zip(items, sims, bridge):
        order = np.argsort(-row)
        key = T.normalize(t["term"])
        cands = list(dict.fromkeys(cluster_of[int(i)] for i in order[:200]))[:CANDIDATES]
        top = [cluster_of[int(i)] for i in order[:CONFIRM_K]]
        per_vendor = [{cluster_of[key_index[k]] for k in dic["vendor_keys"][v]} for v in br["vendors"]]
        seen = collections.Counter(c for s in per_vendor for c in s)
        both = [c for c in cands if seen[c] >= 2]
        every = [c for c, k in seen.items() if k == len(per_vendor)]
        pick = both[0] if len(both) == 1 else (every[0] if not both and len(every) == 1 else None)
        out.append({"e": t["term"] in dic["raw"], "n": key in key_index, "d": maj[cluster_of[key_index[key]]] if key in key_index else None,
                    "s": round(float(row[order[0]]), 4), "c": bool(len(set(top)) == 1 and row[order[0]] >= threshold),
                    "k": [maj[c] for c in cands], "x": dic["concept"][int(order[0])], "b": None if pick is None else maj[pick]})
    return out


def main():
    sys.stdout.reconfigure(encoding="utf-8")
    expr, rows = T.build()
    dic = dictionary(expr, rows)
    items = T.internal_terms()
    bridge = T.bridges(rows)
    (RAW / "vectors").mkdir(parents=True, exist_ok=True)
    res = {"env": {"os": platform.platform(), "python": platform.python_version(), "onnxruntime": ort.__version__, "numpy": np.__version__,
                   "cpu_threads": os.cpu_count()},
           "settings": {"mutual_k": MUTUAL_K, "confirm_k": CONFIRM_K, "candidates": CANDIDATES, "levels_percentile": LEVELS, "modes": MODES},
           "data": {"seed": T.SEED, "vendors": len(rows), "raw_expressions": len(dic["raw"]), "expressions": len(dic["keys"]),
                    "dictionary_sha256": hashlib.sha256("\n".join(dic["surface"]).encode("utf-8")).hexdigest()},
           "terms": [{**t, "bridge_order": round(b["order"], 4)} for t, b in zip(items, bridge)], "models": {}, "configs": {}}
    for name in MODELS:
        try:
            t0 = time.time()
            emb = Embedder(name)
            load_s = time.time() - t0
        except Exception as exc:                                    # recorded as "not run", the other models continue
            res["models"][name] = {"status": "not run", "error": type(exc).__name__ + ": " + str(exc)[:200]}
            continue
        info = {**emb.info, "load_s": round(load_s, 1), "modes": {}}
        for mode, template in MODES.items():
            t0 = time.time()
            x = emb([template.format(t=s) for s in dic["surface"]])
            q = emb([template.format(t=t["term"]) for t in items])
            secs = time.time() - t0
            np.save(RAW / "vectors" / f"{name}_{mode}_expr.npy", x)
            np.save(RAW / "vectors" / f"{name}_{mode}_terms.npy", q)
            sim = x @ x.T
            np.fill_diagonal(sim, -1.0)
            top = np.argsort(-sim, axis=1)[:, :MUTUAL_K]
            nearest = sim[np.arange(len(sim)), top[:, 0]]
            info["dim"] = int(x.shape[1])
            info["modes"][mode] = {"embed_s": round(secs, 1), "texts": len(x) + len(q), "texts_per_s": round((len(x) + len(q)) / secs, 1),
                                   "nearest_similarity": {str(p): round(float(np.percentile(nearest, p)), 4) for p in (5, 25, 50, 75, 95)}}
            for level, pct in LEVELS.items():
                th = float(np.percentile(nearest, pct))
                cluster_of = clusters(sim, top, th)
                maj, count = majority(cluster_of, dic["concept"])
                res["configs"][f"{name}|{mode}|{level}"] = {"threshold": round(th, 4), "cluster": cluster_metrics(cluster_of, dic["concept"], maj, count),
                                                           "terms": link(q, x, cluster_of, maj, th, dic, items, bridge)}
        res["models"][name] = info
        del emb
    (RAW / "vectors" / "surface.json").write_text(json.dumps(dic["surface"], ensure_ascii=False), encoding="utf-8")
    print(json.dumps(res, ensure_ascii=False, separators=(",", ":")))


if __name__ == "__main__":
    main()
