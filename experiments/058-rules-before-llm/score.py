"""규칙 결과·LLM 답·정답을 같은 모양으로 놓고 채점한다. 답 = (kind, [{q, lo, hi}])"""
import csv, json, sys
from pathlib import Path
H = Path(__file__).parent; sys.path.insert(0, str(H/'input'))
import unit_rules
# 이름만 다르고 같은 숫자인 물리량(본 결과를 보기 전에 정함)
SAME = dict(pressure_g='pressure', pressure_a='pressure', sound_level='level', count='number', ratio_fs='ratio')
Q = lambda q: SAME.get(q, q)
def raw_of(v): return (v['value']+' '+v['header_unit']).strip()   # 머리글 단위는 값 뒤에 붙여 규칙에 준다
def by_rule(v):
    """규칙이 처리했으면 답, 아니면 None(LLM으로 넘김)"""
    r = unit_rules.parse(raw_of(v), v['item'])
    if r['status'] == 'code': return 'code', []
    if r['status'] != 'ok': return None
    el = [dict(q=p['q'], lo=p.get('lo', p.get('value')), hi=p.get('hi', p.get('value'))) for p in r['parts']]
    return ('range' if any(e['lo'] != e['hi'] for e in el) else 'value'), el
def by_gold(g):
    """맞는 답 목록(대부분 1개)"""
    f = lambda t, s: (t, [dict(q=e['q'], lo=e.get('lo', e.get('x')), hi=e.get('hi', e.get('x'))) for e in json.loads(s)])
    return [f(g['type'], g['elements'])] + ([f(g['type'], g['alt'])] if g.get('alt') else [])
def near(a, b): return abs(a-b) <= max(1e-3*abs(b), 1e-12)
def same(a, b):
    num = lambda k: k in ('value','range')
    if num(a[0]) != num(b[0]) or (not num(a[0]) and a[0] != b[0]): return False
    return len(a[1]) == len(b[1]) and all(Q(x['q']) == Q(y['q']) and near(x['lo'], y['lo']) and near(x['hi'], y['hi']) for x, y in zip(a[1], b[1]))
def grade(ans, golds):
    """-> dict(ok, hold, silent, x10, wrongq). 조용한 오답 = 틀렸는데 보류하지 않음"""
    r = dict(ok=0, hold=0, silent=0, x10=0, wrongq=0)
    if any(same(ans, g) for g in golds): r['ok'] = 1; r['hold'] = int(ans[0] == 'abstain'); return r
    if ans[0] == 'abstain': r['hold'] = 1; return r
    r['silent'] = 1; g = golds[0]
    if ans[1] and g[1]:
        if len(ans[1]) == len(g[1]):
            ps = list(zip(ans[1], g[1])); r['wrongq'] = int(any(Q(x['q']) != Q(y['q']) for x, y in ps))
            if not r['wrongq']:
                for x, y in ps:
                    for k in ('lo','hi'):
                        if y[k] and (x[k] == 0 or not .1 < abs(x[k]/y[k]) < 10): r['x10'] = 1
        else: r['wrongq'] = int({Q(x['q']) for x in ans[1]} != {Q(y['q']) for y in g[1]})
    return r
def load():
    v = list(csv.DictReader(open(H/'values.csv', encoding='utf-8'))); g = {r['id']: r for r in csv.DictReader(open(H/'gold.csv', encoding='utf-8'))}
    return v, g
def show(a): return a[0] if not a[1] else '; '.join(f"{e['lo']:.6g}"+('' if e['lo'] == e['hi'] else f"~{e['hi']:.6g}")+' '+e['q'] for e in a[1])
