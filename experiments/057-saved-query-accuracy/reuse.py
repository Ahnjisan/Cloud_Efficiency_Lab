"""Experiment 057: put the values of a new condition into a saved query. Written before any answer of the main run was read.

A value is swapped only when it corresponds to exactly one parameter. Everything else is "not reusable", with the reason.
"""
import re

ANCHOR = {"source", "spec_id", "spec_name"}
NUMBER = r"[-+]?(?:\d{1,3}(?:,\d{3})+|\d+)(?:\.\d+)?(?:[eE][-+]?\d+)?"
QUANTITY = re.compile(rf"(?<![\w.])({NUMBER})\s*(개|비트|[^\s\d가-힣~,.()\[\]]*)")
LIMIT = re.compile(r"\bLIMIT\s+(\d+|\$(\w+))", re.I)


class NotReusable(Exception):
    pass


def number(text):
    return float(text.replace(",", ""))


def same(a, b):
    return abs(a - b) <= 1e-9 * max(abs(a), abs(b))


def quantities(condition, spec_name, context):
    """[(value, unit)] written in a normalized condition, without the numbers of the spec name and context."""
    text = condition.replace("\u2212", "-").replace("\u00b5", "\u03bc")
    for part in (context, spec_name):
        part = part.replace("\u00b5", "\u03bc")
        if part and part in text:
            text = text.replace(part, " ", 1)
        elif part:
            raise NotReusable("condition text changed")
    return [(number(n), unit) for n, unit in QUANTITY.findall(text)]


def substitute(query, params, old, new):
    """Parameters for the new condition. old and new are quantities() of the saved and the new condition."""
    if not old or len(old) != len(new):
        raise NotReusable("different number of values")
    if [u for _, u in old] != [u for _, u in new]:
        raise NotReusable("different unit")
    limit_names = {m[2] for m in LIMIT.finditer(query) if m[2]}
    body = LIMIT.sub("", query)
    literals = [number(n) for n in re.findall(rf"(?<![\w.$])({NUMBER})(?![\w])", re.sub(r"\$\w+", "", body))]
    if any(same(x, v) for x in literals for v, _ in old):
        raise NotReusable("value written in the query")

    slots = []                                                      # (parameter, index in a list or None, value)
    for name, value in params.items():
        if name in ANCHOR | limit_names:
            continue
        for i, x in enumerate(value) if isinstance(value, list) else [(None, value)]:
            if isinstance(x, bool) or x is None:
                continue
            if isinstance(x, (int, float)):
                slots.append((name, i, float(x)))
            elif isinstance(x, str) and re.fullmatch(NUMBER, x.strip()):
                slots.append((name, i, number(x)))
            elif isinstance(x, str) and re.search(r"\d", x):
                raise NotReusable("value inside a text parameter")
            elif not isinstance(x, str):
                raise NotReusable("nested parameter")
    taken = {}
    for k, (value, _) in enumerate(old):
        hits = [s for s in slots if same(s[2], value)]
        if not hits:
            raise NotReusable("no parameter holds the value")
        if len(hits) > 1:
            raise NotReusable("several parameters hold the value")
        if hits[0][:2] in taken:
            raise NotReusable("two values share a parameter")
        taken[hits[0][:2]] = new[k][0]
    if len(taken) != len(slots):
        raise NotReusable("a parameter with an unknown number")

    result = {k: list(v) if isinstance(v, list) else v for k, v in params.items()}
    for (name, i), value in taken.items():
        before = result[name] if i is None else result[name][i]
        value = int(value) if value == int(value) else value
        value = str(value) if isinstance(before, str) else value
        if i is None:
            result[name] = value
        else:
            result[name][i] = value
    return result
