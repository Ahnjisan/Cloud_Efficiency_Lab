"""사후 분석(본 결과를 본 뒤 추가). 판정에는 쓰지 않는다.
1) 오답 가운데 '숫자를 잘못 읽은 것'과 '맞는 숫자에 더 적거나 덜 적은 것'을 나눈다.
2) 같은 스펙이 자주 반복되는 자료에서 묶음이 얼마나 커지는지 기존 1,029개로 가늠한다(항목 이름만 쓴다)."""
import csv, json
from analyze import *
from score import near, Q
def contains(a, b):
    """b의 원소가 모두 a에 있는가"""
    rest = list(a)
    for y in b:
        h = next((x for x in rest if Q(x['q']) == Q(y['q']) and near(x['lo'], y['lo']) and near(x['hi'], y['hi'])), None)
        if h is None: return False
        rest.remove(h)
    return True
vs, gold = load(); gs = {i: by_gold(g) for i, g in gold.items()}; rule = {v['id']: by_rule(v) for v in vs}; L = {f'{a}{r}': answers(H/f'runs/{a}{r}.jsonl') for a in 'ABD' for r in RUNS}
pick = dict(A=lambda i, r: L[f'A{r}'][i], B=lambda i, r: L[f'B{r}'][i], C=lambda i, r: rule[i] or L[f'A{r}'][i], D=lambda i, r: rule[i] or L[f'D{r}'][i])
def bad(a, g):
    if not grade(a, g)['silent']: return 0
    return int(not (a[1] and g[0][1] and (contains(a[1], g[0][1]) or contains(g[0][1], a[1]))))
S = {a: {v['id']: sum(bad(f(v['id'], r), gs[v['id']]) for r in RUNS)/3 for v in vs} for a, f in pick.items()}
out = dict(misread={}, code_wrong=[v['id'] for v in vs if rule[v['id']] and grade(rule[v['id']], gs[v['id']])['silent']])
for k in ('table','catalog','all'):
    s = [v for v in vs if k in (v['kind'], 'all')]; o = {a: sum(S[a][v['id']] for v in s) for a in 'ABCD'}
    for a, b in (('C','A'),('D','B')): o[f'{a}-{b}'] = boot([S[a][v['id']]-S[b][v['id']] for v in s], [v['product'] for v in s])
    out['misread'][k] = o | dict(n=len(s))
hu = [v for v in vs if v['header_unit']]; out['header_unit'] = dict(n=len(hu), code=sum(rule[v['id']] is not None for v in hu))
p = H/'input/시험결과_1029개.csv'
if p.exists():
    r = [dict(kind='old', item=x['항목'], value=x['원문'], header_unit='') for x in csv.DictReader(open(p, encoding='utf-8-sig'))]; left = [v for v in r if by_rule(v) is None]
    out['old_1029'] = dict(values=len(r), calls_B=len(groups(r)), to_llm=len(left), calls_D=len(groups(left)))
json.dump(out, open(H/'results/posthoc.json', 'w', encoding='utf-8', newline='\n'), ensure_ascii=False, indent=1); print(json.dumps(out, ensure_ascii=False))
