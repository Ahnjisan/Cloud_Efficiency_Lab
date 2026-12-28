"""Experiment 057, stage 0 step 4: 48 random conditions of the specs that passed the load check, as a table for a person to check.

  python -B review.py <poc checkout> > review-48.md
"""
from collections import Counter
from pathlib import Path
import json
import random
import sys

import sample as S

HERE = Path(__file__).resolve().parent
SEED, N = 57, 48
REVISED = "DigiKey_2064"       # answers changed after the review on 2026-12-29


def pick():
    data = json.loads((HERE / "sample.json").read_text(encoding="utf-8"))
    ok = json.loads((HERE / "load_check.json").read_text(encoding="utf-8"))["specs"]
    pool = [(s, c) for s in data["specs"] if ok[s["spec_id"]]["ok"] for c in s["conditions"]]
    return len(pool), sorted(random.Random(SEED).sample(pool, N), key=lambda x: x[1]["id"])


def listed(values):
    return "<br>".join(f"{v} ({n})" if n > 1 else v for v, n in Counter(values).items()).replace("|", "\\|")


def main(poc):
    _, _, rows = S.load(poc)
    size, chosen = pick()
    print(f"# 057 검토 표: 조건 {N}개\n")
    print(f"본 판정에 쓰는 조건 {size}개에서 시드 {SEED}로 뽑았다. 괄호 안은 상품 수다. 상품 번호는 `sample.json`의 같은 조건 번호에 있다.\n")
    print("**확인할 것:** \"정답에 넣은 값\"이 모두 조건에 맞고, \"뺀 값\"에는 맞는 것이 없는가?\n")
    print("**검토 결과(2026-12-29):** 45개는 그대로 맞음. ✎ 표시한 PSRR은 검토 의견에 따라 정답을 고쳤다. 저장된 값이 범위면 조건의 값이 그 안에 있을 때 정답이고, \"이상~이하\"는 범위 전체가 들어갈 때만 정답이다.\n")
    print("| # | 조건 번호 | 스펙 | 맥락 | 조건 | 정답 수 | 정답에 넣은 값 | 뺀 값 |\n|---:|---|---|---|---|---:|---|---|")
    for i, (s, c) in enumerate(chosen, 1):
        answer = set(c["answer"])
        inside = [v for item, v in rows[s["spec_id"]] if item in answer]
        outside = [v for item, v in rows[s["spec_id"]] if item not in answer]
        print(f"| {i}{' ✎' if s['spec_id'] == REVISED and c['kind'] != 'between' else ''} | {c['id']} | {s['spec_name']} | {c['context']} | **{c['request_value']}** | {len(answer)} | {listed(inside)} | {listed(outside)} |")


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8", newline="\n")
    main(sys.argv[1])
