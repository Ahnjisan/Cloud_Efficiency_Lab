"""runs/*.jsonl + gold.csv → results/. LLM을 부르지 않는다. 정답이 바뀌면 이 코드만 다시 돌린다."""
import collections, csv, json, math, random, re, sys
import numpy as np
from llm import H, answers
from score import load, by_rule, by_gold, grade, show, same
sys.stdout.reconfigure(encoding='utf-8')
RUNS = (1, 2, 3); LIMIT = 500; M = ('ok','hold','silent','x10','wrongq')
norm = lambda s: re.sub(r'\s+', '', s).lower()
def singles(vs): return [[v] for v in vs]
def groups(vs, n=20):
    g = collections.OrderedDict()
    for v in vs: g.setdefault((v['kind'], norm(v['item'])), []).append(v)
    return [x[i:i+n] for x in g.values() for i in range(0, len(x), n)]
def boot(diff, prod, seed=58, n=10000):
    """제품을 통째로 다시 뽑는다"""
    ps = sorted(set(prod)); ix = {p: i for i, p in enumerate(ps)}; s = np.zeros(len(ps)); c = np.zeros(len(ps))
    for d, p in zip(diff, prod): s[ix[p]] += d; c[ix[p]] += 1
    k = np.random.default_rng(seed).integers(0, len(ps), (n, len(ps))); r = s[k].sum(1)/c[k].sum(1)
    return s.sum()/c.sum(), *np.percentile(r, [2.5, 97.5])
def judge(lo, hi, x_new, x_old):
    if hi < .02 and x_new <= x_old: return '통과'
    return '실패' if lo > .02 else '판단 보류'
def compare(G, arm, base, vs):
    """G[방식][값 번호] = 실행별 채점 목록"""
    m = lambda a, v, k: sum(g[k] for g in G[a][v['id']])/len(G[a][v['id']])
    d, lo, hi = boot([m(arm, v, 'silent')-m(base, v, 'silent') for v in vs], [v['product'] for v in vs])
    x = [sum(m(a, v, 'x10') for v in vs) for a in (arm, base)]
    return dict(diff=d, lo=lo, hi=hi, x10_new=x[0], x10_old=x[1], verdict=judge(lo, hi, *x))
def usage(path, keep=None):
    """keep: 이 값들의 호출만 센다(C는 A 기록에서 LLM 몫만)"""
    u = collections.Counter()
    for l in open(path, encoding='utf-8'):
        d = json.loads(l)
        if keep is not None and not set(d['ids']) <= keep: continue
        if d.get('text') is None: u['api_error'] += 1; continue
        u['calls'] += 1; u['cost'] += d['cost']; u['sec'] += d['sec']; u['retry'] += d['attempt'] > 0; u['bad'] += not d['ok']
        for k, x in d['usage'].items(): u[k] += x
    return u
def main():
    vs, gold = load(); out = H/'results'; out.mkdir(exist_ok=True); R = {}
    rule = {v['id']: by_rule(v) for v in vs}; llm = {i for i, a in rule.items() if a is None}; gs = {i: by_gold(g) for i, g in gold.items()}
    ans = {a: {v['id']: [] for v in vs} for a in 'ABCD'}; use = {a: [] for a in 'ABCD'}
    for r in RUNS:
        A, B, D = (answers(H/f'runs/{x}{r}.jsonl') for x in 'ABD')
        for v in vs:
            i = v['id']; ans['A'][i].append(A[i]); ans['B'][i].append(B[i]); ans['C'][i].append(rule[i] or A[i]); ans['D'][i].append(rule[i] or D[i])
        for a in 'ABD': use[a].append(usage(H/f'runs/{a}{r}.jsonl'))
        use['C'].append(usage(H/f'runs/A{r}.jsonl', llm))
    G = {a: {i: [grade(x, gs[i]) for x in xs] for i, xs in ans[a].items()} for a in ans}
    R['routing'] = {k: dict(n=sum(v['kind'] == k for v in vs), code=sum(v['kind'] == k and v['id'] not in llm for v in vs)) for k in ('table','catalog')}
    for k in ('table','catalog','all'):
        s = [v for v in vs if k in (v['kind'], 'all')]
        R[k] = dict(metrics={a: {m: sum(g[m] for v in s for g in G[a][v['id']])/3 for m in M} | dict(n=len(s)) for a in 'ABCD'},
                    per_run={a: [sum(G[a][v['id']][r][m] for v in s) for r in range(3) for m in ('silent',)] for a in 'ABCD'},
                    **{f'{a}-{b}': compare(G, a, b, s) for a, b in (('C','A'),('D','B'),('B','A'),('D','A'))})
        cs = [v for v in s if v['id'] not in llm]; R[k]['code_only'] = {m: sum(grade(rule[v['id']], gs[v['id']])[m] for v in cs) for m in M} | dict(n=len(cs))
    U = {a: {k: sum(u[k] for u in us)/3 for k in ('calls','cost','sec','input_tokens','cache_creation_input_tokens','cache_read_input_tokens','output_tokens','retry','bad','api_error')} for a, us in use.items()}
    R['usage'] = U; R['batch'] = dict(B=len(vs)/len(groups(vs)), D=len(llm)/len(groups([v for v in vs if v['id'] in llm])))
    R['cut'] = {a: 1-U[a]['calls']/U['A']['calls'] for a in 'BCD'}
    R['scale'] = [dict(arm=a, values=n, calls=(c := math.ceil(n*U[a]['calls']/len(vs))), days=math.ceil(c/LIMIT), usd=n*U[a]['cost']/len(vs)) for n in (1000, 10000, 100000) for a in 'ABCD']
    json.dump(R, open(out/'summary.json', 'w', encoding='utf-8', newline='\n'), ensure_ascii=False, indent=1)
    W = lambda name, head, rows, enc='utf-8': (lambda f: (csv.writer(f, lineterminator='\n').writerows([head, *rows]), f.close()))(open(out/name, 'w', encoding=enc, newline=''))
    W('answers.csv', ['id','route','gold',*[f'{a}{r}' for a in 'ABCD' for r in RUNS],*[f'silent_{a}{r}' for a in 'ABCD' for r in RUNS]],
      [[v['id'], 'llm' if v['id'] in llm else 'code', show(gs[v['id']][0]), *[show(ans[a][v['id']][r-1]) for a in 'ABCD' for r in RUNS], *[G[a][v['id']][r-1]['silent'] for a in 'ABCD' for r in RUNS]] for v in vs])
    W('wrong.csv', ['방식','실행','값 번호','종류','제품','항목','원문','머리글 단위','정답','낸 답','10배 이상','물리량 틀림'],
      [[a, r, v['id'], v['kind'], v['product'], v['item'], v['value'], v['header_unit'], show(gs[v['id']][0]), show(ans[a][v['id']][r-1]), g['x10'], g['wrongq']]
       for a in 'ABCD' for v in vs for r in RUNS for g in [G[a][v['id']][r-1]] if g['silent']])
    # 방식 이름을 가린 불일치 표(사용자가 120개를 다 적은 뒤에 준다)
    rng = random.Random(58); rows, keys = [], []
    for v in vs:
        i = v['id']; c = [('정답', gs[i][0]), ('LLM', ans['A'][i][0])] + ([('코드', rule[i])] if rule[i] else [])
        if all(same(x[1], y[1]) for x in c for y in c): continue
        rng.shuffle(c); n = len(rows)+1; rows.append([n, i, v['item'], v['value'], v['header_unit'], v['source'], *[show(x[1]) for x in c], *['']*(3-len(c)), '']); keys.append([n, i, *[x[0] for x in c]])
    z = list(zip(rows, keys)); rng.shuffle(z)
    b = H/'after-review'; b.mkdir(exist_ok=True)
    for name, head, rs in (('불일치_이름가림.csv', ['번호','값 번호','항목','원문','머리글 단위','출처','가','나','다','맞는 것'], [x[0] for x in z]), ('불일치_열쇠.csv', ['번호','값 번호','가','나','다'], [x[1] for x in z])):
        with open(b/name, 'w', encoding='utf-8-sig', newline='') as f: csv.writer(f).writerows([head, *rs])
    print('완료', len(vs), '값 / 코드', len(vs)-len(llm), '/ 불일치', len(rows))
    return R
if __name__ == '__main__': main()
