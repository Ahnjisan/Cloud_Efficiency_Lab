"""본 실행: A, B, D를 3번씩. 이미 끝난 호출은 건너뛴다."""
from llm import H, run
from score import load, by_rule
from analyze import singles, groups
vs, _ = load(); rest = [v for v in vs if by_rule(v) is None]
for r in (1, 2, 3):
    for a, b in (('A', singles(vs)), ('B', groups(vs)), ('D', groups(rest))):
        if not run(b, H/f'runs/{a}{r}.jsonl'): raise SystemExit('멈춤')
