"""summary.json의 숫자를 원본(runs, gold.csv, values.csv, 규칙 코드)에서 따로 짠 코드로 다시 계산해 맞춰 본다. score.py·analyze.py를 쓰지 않는다."""
import ast, csv, json, math, random, sys
from collections import defaultdict
from fractions import Fraction
from pathlib import Path
H = Path(__file__).parent; sys.path.insert(0, str(H/'input')); from unit_rules import parse
V = list(csv.DictReader(open(H/'values.csv', encoding='utf-8'))); GO = {r['id']: r for r in csv.DictReader(open(H/'gold.csv', encoding='utf-8'))}
n1 = {'pressure_g':'pressure','pressure_a':'pressure','sound_level':'level','count':'number','ratio_fs':'ratio'}; nq = lambda q: n1.get(q, q)
def ev(s):
    assert set(s) <= set('0123456789+-*/().eE '), s
    return float(eval(compile(ast.parse(s.strip(), mode='eval'), '', 'eval'), {'__builtins__': {}}))
def flat(k, it): return ('n', tuple((nq(q), a, b) for q, a, b in it)) if k in ('value','range') else (k, ())
gold = {i: [flat(g['type'], [(e['q'], e.get('x', e.get('lo')), e.get('x', e.get('hi'))) for e in json.loads(t)]) for t in (g['elements'], g['alt']) if t] for i, g in GO.items()}
def rul(v):
    r = parse((v['value']+' '+v['header_unit']).strip(), v['item'])
    if r['status'] == 'code': return ('code', ())
    if r['status'] == 'ok': return flat('value', [(p['q'], p['value'] if 'value' in p else p['lo'], p['value'] if 'value' in p else p['hi']) for p in r['parts']])
R = {v['id']: rul(v) for v in V}; LL = {}; use = defaultdict(lambda: [0, 0., 0., 0]); cset = {i for i in R if R[i] is None}
P = dict(input_tokens=1e-7, cache_creation_input_tokens=1.25e-7, cache_read_input_tokens=1e-8, output_tokens=5e-7)
for a in 'ABD':
    for r in '123':
        for l in open(H/f'runs/{a}{r}.jsonl', encoding='utf-8'):
            d = json.loads(l); c = sum(d['usage'][k]*p for k, p in P.items()); assert abs(c-d['cost']) < 1e-9 and d['ok']
            for arm in ([a, 'C'] if a == 'A' and d['ids'][0] in cset else [a]): u = use[arm]; u[0] += 1; u[1] += c; u[2] += d['sec']; u[3] += d['usage']['output_tokens']
            for x in json.loads(d['text'])['answers']:
                LL[a, r, d['ids'][x['n']-1]] = flat(x['kind'], [(i['quantity'], ev(i['lo']), ev(i['hi'] or i['lo'])) for i in x['items']])
def eq(a, b): return a[0] == b[0] and len(a[1]) == len(b[1]) and all(p[0] == q[0] and all(math.isclose(p[j], q[j], rel_tol=1e-3, abs_tol=1e-12) or abs(p[j]-q[j]) <= 1e-3*abs(q[j]) for j in (1, 2)) for p, q in zip(a[1], b[1]))
S = json.load(open(H/'results/summary.json', encoding='utf-8')); bad = checked = 0
def chk(name, x, y, tol=1e-6):
    global bad, checked; checked += 1
    if abs(x-y) > tol: bad += 1; print('다름', name, x, y)
sil = {}
for arm in 'ABCD':
    for v in V:
        i = v['id']; t = []
        for r in '123':
            a = (R[i] if arm in 'CD' and R[i] else None) or LL['A' if arm == 'C' else arm, r, i]; ok = any(eq(a, g) for g in gold[i]); t.append((ok, a[0] == 'abstain', not ok and a[0] != 'abstain'))
        sil[arm, i] = [sum(x[j] for x in t)/3 for j in range(3)]
for k in ('table','catalog','all'):
    vs = [v for v in V if k in (v['kind'], 'all')]
    for arm in 'ABCD':
        for j, m in enumerate(('ok','hold','silent')): chk(f'{k} {arm} {m}', sum(sil[arm, v['id']][j] for v in vs), S[k]['metrics'][arm][m])
    for a, b in (('C','A'),('D','B'),('B','A')):
        g = defaultdict(lambda: [0., 0])
        for v in vs: g[v['product']][0] += sil[a, v['id']][2]-sil[b, v['id']][2]; g[v['product']][1] += 1
        g = list(g.values()); chk(f'{k} {a}-{b} 차이', sum(x for x, _ in g)/len(vs), S[k][f'{a}-{b}']['diff'])
        rng = random.Random(1); bs = sorted((lambda s: sum(x for x, _ in s)/sum(n for _, n in s))(rng.choices(g, k=len(g))) for _ in range(10000))
        chk(f'{k} {a}-{b} 하한(다른 난수)', bs[250], S[k][f'{a}-{b}']['lo'], .002); chk(f'{k} {a}-{b} 상한(다른 난수)', bs[9750], S[k][f'{a}-{b}']['hi'], .002)
for a in 'ABCD':
    for x, k in zip(use[a], ('calls','cost','sec','output_tokens')): chk(f'{a} {k}', x/3, S['usage'][a][k], 1e-5)
    chk(f'{a} 줄어든 비율', 1-use[a][0]/use['A'][0], S['cut'].get(a, 0))
for s in S['scale']: c = math.ceil(Fraction(s['values']*use[s['arm']][0], 3*len(V))); chk('호출', c, s['calls']); chk('날', -(-c//500), s['days']); chk('금액', s['values']*use[s['arm']][1]/3/len(V), s['usd'])
print(f'{checked}개 숫자 대조, 다른 것 {bad}개'); sys.exit(bool(bad))
