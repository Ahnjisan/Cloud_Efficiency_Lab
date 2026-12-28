"""Experiment 057, stage 0 steps 1 and 3: draw the specs and write 12 conditions per spec. No LLM, no database.

The PoC checkout is read only and stays outside this repository:

  py -3 -B sample.py <poc checkout> > sample.json

A condition is kept only if its answer does not depend on how an unclear value is read (120...170mA as a single
number, K as 1000 or 1024, "12/2" as a count): every reading must give the same list of items.
"""
from collections import Counter, defaultdict
from itertools import combinations
from pathlib import Path
import json
import random
import re
import sys

SEED = 57
TARGET = {"scalar": 20, "other": 20}
PILOT = 3
KINDS_PER_SPEC, VALUES_PER_KIND, TRIES = 3, 4, 400
NUM = r"[-+]?\d+(?:\.\d+)?"
RANGE_LIKE_MIXED = {"DigiKey_276", "TME_98", "TME_364"}      # supply/output voltages written as ranges, some as one number
SPAN = {"DigiKey_2064"}      # PSRR: "80dB ~ 65dB" meets "70dB" because 70 lies inside it (decided by the reviewer, see README design log)
PREFIX = {"p": 1e-12, "n": 1e-9, "µ": 1e-6, "μ": 1e-6, "m": 1e-3, "k": 1e3, "K": 1e3, "M": 1e6, "G": 1e9}
BASES = ("V/µs", "V/μs", "bit", "B", "Hz", "V", "A", "s", "dB", "Ω", "%", "°C", "pcs.", "mm")
SCALAR_KINDS = ("eq", "ge", "le", "gt", "lt", "between", "in")
RANGE_KINDS = ("eq", "contains", "ge", "le", "gt", "lt")
KOREAN = {"eq": "일치", "ge": "이상", "le": "이하", "gt": "초과", "lt": "미만", "between": "범위", "in": "여러 값 중 하나", "contains": "값을 포함하는 범위"}


def factor(unit, k):
    """Multiplier of a unit such as mV, KB or Kbit; k is 1000 or 1024 and only matters for memory sizes."""
    if unit in ("", *BASES):
        return 1.0
    prefix, base = unit[0], unit[1:]
    if base not in BASES or prefix not in PREFIX:
        raise ValueError(f"unknown unit {unit!r}")
    if base in ("B", "bit"):
        return {"K": k, "k": k, "M": k * k}[prefix]
    return PREFIX[prefix]


class Number:
    """A number with the text it had in the data."""

    implied = False      # True for the 0 we put below "최대 180kHz"; never used as a condition value

    def __init__(self, number, unit, k=1000):
        self.value, self.text = float(number) * factor(unit, k), f"{number}{unit}"


def simple(raw, k):
    """'32MHz', '±2%', '0.2V @ 150mA', '120...170mA', '500kHz ~ 2MHz', '최대 180kHz' -> [(low, high)]."""
    text = re.split(r"@|\(", raw)[0].replace("±", "").replace(" DC", "").replace("db", "dB")
    unit = r"\s*([a-zA-Zµμ°Ω%/.]*?s?\.?)"
    out = []
    for part in text.split(","):
        m = re.match(rf"^\s*({NUM}){unit}\s*(?:\.\.\.|~)\s*({NUM}){unit}\s*$", part)
        if m:
            u2 = m[4].strip()
            out.append((Number(m[1], m[2].strip() or u2, k), Number(m[3], u2, k)))
            continue
        m = re.match(rf"^\s*(최대)?\s*({NUM}){unit}\s*(?:최소)?\s*$", part)
        if m:
            n = Number(m[2], m[3].strip(), k)
            low = n
            if m[1]:
                low = Number("0", m[3].strip(), k)
                low.implied = True
            out.append((low, n))
    return out


def one(number, unit="", k=1000):
    n = Number(number, unit, k)
    return (n, n)


def count_k(text, k):
    """'2K' or '256k' words."""
    m = re.match(r"^(\d+)([kK]?)$", text)
    n = Number(m[1], "", k)
    n.value, n.text = float(m[1]) * (k if m[2] else 1), text
    return (n, n)


def readings(spec_id, value_type, raw, k):
    """target -> alternative readings of one catalogue value. Each reading is an interval (a single number has low == high)."""
    raw = raw.strip()
    if spec_id == "DigiKey_155":
        m = re.match(r"^([\d.]+)(K?B)\((\w+) x (\d+)\)$", raw)
        return {"전체 용량": [one(m[1], m[2], k)], "주소 수": [count_k(m[3], k)], "비트 폭": [one(m[4])]} if m else {}
    if spec_id == "DigiKey_156":
        m = re.match(r"^(\w+) x (\d+)$", raw)
        return {"주소 수": [count_k(m[1], k)], "비트 폭": [one(m[2])]} if m else {}
    if spec_id == "TME_407":
        words, width = [], []
        for part in raw.replace("bit", "").split("/"):
            *left, last = part.split("x")
            width.append(one(last))
            words += [count_k(x, k) for x in left]
            if len(left) > 1:
                words.append(one(str(int(left[0]) * int(left[1]))))
        return {"주소 수": words, "비트 폭": width}
    if spec_id == "DigiKey_519":
        m = re.match(r"^A/D (\d+)(?:/(\d+))?x(\d+)b", raw)
        if not m:
            return {}
        counts = [m[1]] if not m[2] else [m[1], m[2], str(int(m[1]) + int(m[2]))]
        return {"A/D 개수": [one(c) for c in counts], "A/D 비트 수": [one(m[3])]}
    if spec_id == "TME_789":
        parts = raw.split("/")
        counts = parts if len(parts) == 1 else [*parts, str(sum(map(int, parts)))]
        return {"값": [one(c) for c in counts]}
    got = simple(raw, k)
    if not got:
        return {}
    if is_range(spec_id, value_type):
        return {"구간": got, "하한": [(a, a) for a, _ in got], "상한": [(b, b) for _, b in got]}
    return {"값": got}


def is_range(spec_id, value_type):
    return value_type == "range" or spec_id in RANGE_LIKE_MIXED


def close(a, b):
    return abs(a - b) <= 1e-9 * max(1e-15, abs(a), abs(b))


def satisfied_span(kind, reading, values):
    """The stored value is a span. A single wanted number must lie inside it; a wanted interval or bound must cover all of it."""
    low, high = sorted(n.value for n in reading)
    ge = lambda x, v: x > v or close(x, v)
    return {"eq": lambda: ge(values[0], low) and ge(high, values[0]), "in": lambda: any(ge(v, low) and ge(high, v) for v in values),
            "between": lambda: ge(low, values[0]) and ge(values[-1], high), "ge": lambda: ge(low, values[0]), "le": lambda: ge(values[0], high),
            "gt": lambda: not ge(values[0], low), "lt": lambda: not ge(high, values[0])}[kind]()


def satisfied(kind, target, reading, values):
    """True / False, or None when only a part of an interval satisfies the condition."""
    low, high = reading[0].value, reading[1].value
    if low > high and target not in ("구간", "하한", "상한"):
        reading, low, high = reading[::-1], high, low               # "80dB ~ 65dB"
    ge = lambda x, v: x > v or close(x, v)
    if target == "구간":
        if kind == "eq":
            return close(low, values[0]) and close(high, values[1])
        return ge(values[0], low) and ge(high, values[0])           # contains
    if close(low, high):
        x = low
        return {"eq": lambda: close(x, values[0]), "in": lambda: any(close(x, v) for v in values), "ge": lambda: ge(x, values[0]), "le": lambda: ge(values[0], x),
                "gt": lambda: not ge(values[0], x), "lt": lambda: not ge(x, values[0]), "between": lambda: ge(x, values[0]) and ge(values[1], x)}[kind]()
    ends = [satisfied(kind, target, (r, r), values) for r in reading]
    if kind in ("ge", "le", "gt", "lt"):
        return ends[0] if ends[0] == ends[1] else None
    if kind == "between":
        if all(ends):
            return True
        return None if ge(values[1], low) and ge(high, values[0]) else False
    return None if any(ge(v, low) and ge(high, v) for v in values) else False


class Spec:
    def __init__(self, spec_id, name, value_type, rows):
        self.id, self.name, self.type, self.rows = spec_id, name, value_type, rows
        self.parsed = {k: [(item, readings(spec_id, value_type, raw, k)) for item, raw in rows] for k in (1000, 1024)}
        self.items = [item for item, raw in rows if raw.strip() != "-"]

    def answer(self, kind, target, texts):
        """Item list, or None if two readings disagree. `texts` are value texts taken from the data."""
        results = []
        for k, parsed in self.parsed.items():
            lookup = {n.text: n.value for _, r in parsed for alt in r.values() for pair in alt for n in pair}
            values, found = [lookup[t] for t in texts], []
            for item, r in parsed:
                verdicts = {satisfied_span(kind, reading, values) if self.id in SPAN else satisfied(kind, target, reading, values) for reading in r.get(target, [])}
                if kind == "contains" and True in verdicts:
                    verdicts = {True}                                # one of several listed ranges is enough
                if None in verdicts or len(verdicts) > 1:
                    return None
                if verdicts == {True}:
                    found.append(item)
            results.append(sorted(found))
        return results[0] if results[0] == results[1] else None

    def alone(self, text):
        """The value is written as a single number for some item."""
        return any(a.text == b.text == text for _, r in self.parsed[1000] for a, b in r.get("값", []))

    def targets(self, kind):
        names = {t for _, r in self.parsed[1000] for t in r}
        if "구간" in names:
            return ["구간"] if kind in ("eq", "contains") else ["하한", "상한"]
        return [t for t in ("값", "전체 용량", "주소 수", "비트 폭", "A/D 개수", "A/D 비트 수") if t in names]

    def candidates(self, kind, target, size):
        """Value texts from the data, smallest first, one text per number."""
        pairs = [pair for _, r in self.parsed[1000] for pair in r.get(target, [])]
        if target == "구간" and kind == "eq":
            return sorted({(a.text, b.text) for a, b in pairs if not close(a.value, b.value)})
        by_value = {}
        for pair in pairs:
            for n in pair:
                if n.implied:
                    continue
                by_value.setdefault(round(n.value, 15), n.text)
        ordered = [by_value[v] for v in sorted(by_value)]
        if kind == "between":
            return list(combinations(ordered, 2))
        return list(combinations(ordered, size)) if kind == "in" else [(t,) for t in ordered]


def phrase(kind, target, texts):
    """The VALUE field of the PoC request. The target (capacity, lower bound, ...) goes into its CONTEXT field."""
    unit = {"비트 폭": "비트", "A/D 비트 수": "비트", "A/D 개수": "개"}.get(target, "")
    t = [x + unit for x in texts]
    return {"eq": f"{t[0]} ~ {t[-1]}와 일치" if target == "구간" else t[0], "ge": f"{t[0]} 이상", "le": f"{t[0]} 이하", "gt": f"{t[0]} 초과", "lt": f"{t[0]} 미만",
                   "between": f"{t[0]} 이상 {t[-1]} 이하", "in": " 또는 ".join(t), "contains": f"{t[0]} 값을 포함하는 범위"}[kind]


def four_conditions(spec, kind, rng):
    """Four conditions with different answers. Two targets, or lists of 2 and 3 values, are mixed so that K1 and K2 differ."""
    pools = {}
    for target in spec.targets(kind):
        for size in ((2, 3) if kind == "in" else (1,)):
            pool = spec.candidates(kind, target, size)
            rng.shuffle(pool)
            good = []
            for texts in pool[:TRIES]:
                if spec.id in SPAN and kind == "eq" and not spec.alone(texts[0]):
                    continue                                         # keeps the conditions that were already reviewed
                a = spec.answer(kind, target, texts)
                if a and len(a) < len(spec.items):
                    good.append((target, texts, a))
            if good:
                pools[(target, size)] = good
    groups = list(pools)
    rng.shuffle(groups)
    chosen, seen = [], set()
    quota = [2, 2] if len(groups) > 1 else [4]
    for limit in (quota, [4] * len(groups)):                         # second pass fills up from any group
        for group, most in zip(groups, limit):
            taken = 0
            for target, texts, a in pools[group]:
                if len(chosen) == VALUES_PER_KIND or taken == most:
                    break
                if tuple(a) not in seen:
                    seen.add(tuple(a))
                    chosen.append({"kind": kind, "target": target, "values": list(texts), "context": "" if target in ("값", "구간") else target, "request_value": phrase(kind, target, texts), "answer_items": len(a), "answer": a})
                    taken += 1
    return chosen if len(chosen) == VALUES_PER_KIND else None


def conditions(spec, rng, used):
    """Exact match for every spec, then the two least used kinds that fit (ties at random)."""
    pool = RANGE_KINDS if is_range(spec.id, spec.type) else SCALAR_KINDS
    order = sorted(pool[1:], key=lambda k: (used[k], rng.random()))
    out, kinds = [], []
    for kind in (pool[0], *order):
        if len(kinds) < KINDS_PER_SPEC and (got := four_conditions(spec, kind, rng)):
            out += got
            kinds.append(kind)
    if len(kinds) < KINDS_PER_SPEC:
        return None
    used.update(kinds)
    return out


def load(poc):
    read = lambda p: json.loads((Path(poc) / p).read_text(encoding="utf-8-sig"))
    schemas, items = read("load/schema/generated/NumericalSpecSchemas.json"), read("raw/refined/Items.json")
    rows = defaultdict(list)
    for item in items:
        for s in item["specs"]:
            rows[s["spec_id"]].append((item["item_id"], s["spec_value"]))
    return schemas, items, rows


def build(poc):
    schemas, items, rows = load(poc)
    rng = random.Random(SEED)
    frame, skipped = {"scalar": [], "other": []}, {"under_5_values": 0, "several_values_per_item": [], "cannot_make_12_conditions": []}
    for s in schemas:
        spec_id, kind = f"{s['source']}_{s['source_spec_id']}", s["spec_classification"]["value_type"]
        r = rows[spec_id]
        if len({v for _, v in r if v.strip() != "-"}) < 5:
            skipped["under_5_values"] += 1
        elif len(r) != len({i for i, _ in r}):
            skipped["several_values_per_item"].append(spec_id)       # the PoC loader keeps only the first value of an item
        else:
            frame["scalar" if kind == "scalar" else "other"].append(Spec(spec_id, s["spec_name"], kind, r))
    used, main, pilot = Counter(), [], []
    for group, want in TARGET.items():
        order = frame[group][:]
        rng.shuffle(order)
        got = 0
        for spec in order:
            if got == want + (PILOT if group == "scalar" else 0):
                break
            c = conditions(spec, rng, used if got < want else Counter())
            if c is None:
                skipped["cannot_make_12_conditions"].append(spec.id)
                continue
            (main if got < want else pilot).append({"spec_id": spec.id, "spec_name": spec.name, "type": spec.type, "items": len(spec.items), "conditions": [
                {"id": f"{spec.id}-{i:02d}", **x} for i, x in enumerate(c, 1)]})
            got += 1
    types = Counter(s["spec_classification"]["value_type"] for s in schemas)
    return {"seed": SEED, "input_counts": {"schemas": len(schemas), "types": dict(types), "items": len(items)},
            "frame": {k: len(v) for k, v in frame.items()}, "skipped": skipped, "specs": main, "pilot": pilot}


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8", newline="\n")
    print(json.dumps(build(sys.argv[1]), ensure_ascii=False, indent=1))
