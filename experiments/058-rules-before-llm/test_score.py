"""채점·판정 코드에 일부러 틀린 답을 넣는 시험"""
import copy, json
from score import grade, same, load, by_gold
from analyze import boot, judge, compare, groups
from llm import calc, decode
e = lambda q, lo, hi=None: dict(q=q, lo=lo, hi=lo if hi is None else hi)
V = [('value', [e('length', .025)])]; R = [('range', [e('temperature', -40, 85)])]; L = [('value', [e('voltage', 12), e('voltage', 24)])]; N = [('abstain', [])]; K = [('code', [])]
def g(a, b): return {k for k, x in grade(a, b).items() if x}
assert g(V[0], V) == {'ok'} and g(R[0], R) == {'ok'} and g(K[0], K) == {'ok'} and g(N[0], N) == {'ok','hold'}
assert g(('value', [e('length', 25)]), V) == {'silent','x10'}, '1,000배'
assert g(('value', [e('length', .025*1.0005)]), V) == {'ok'} and g(('value', [e('length', .025*1.002)]), V) == {'silent'}, '허용 오차'
assert g(('value', [e('mass', .025)]), V) == {'silent','wrongq'}, '다른 물리량'
assert g(('range', [e('temperature', 85, -40)]), R) == {'silent'}, '뒤바뀐 범위'
assert g(('range', [e('temperature', -40, 80)]), R) == {'silent'}, '한쪽 끝만 맞음'
assert g(('value', [e('temperature', 85)]), R) == {'silent'}, '범위를 값으로'
assert g(('value', [e('voltage', 24), e('voltage', 12)]), L) == {'silent'} and g(('value', [e('voltage', 12)]), L) == {'silent'}, '순서·빠짐'
assert g(V[0], N) == {'silent'}, '보류가 맞는데 답함'
assert g(N[0], V) == {'hold'} and g(K[0], V) == {'silent'} and g(V[0], K) == {'silent'}
assert g(('value', [e('pressure_g', 5)]), [('value', [e('pressure', 5)])]) == {'ok'}
assert g(('value', [e('mass', 1)]), [('value', [e('force', 4.448)]), ('value', [e('mass', 1)])]) == {'ok'}, '두 번째 정답'
# 정답 전체에 오류를 넣어 하나도 놓치지 않는지
vs, gold = load(); num = 0
for v in vs:
    gs = by_gold(gold[v['id']]); assert g(gs[0], gs) <= {'ok','hold'} and 'ok' in g(gs[0], gs)
    if not gs[0][1]: continue
    num += 1; b = copy.deepcopy(gs[0]); x = b[1][0]
    if x['lo'] or x['hi']:
        x['lo'] *= 1000; x['hi'] *= 1000; assert g(b, gs) == {'silent','x10'}, v
    b = copy.deepcopy(gs[0]); b[1][-1]['q'] = 'illuminance'; assert g(b, gs) == {'silent','wrongq'}, v
    b = copy.deepcopy(gs[0]); r = [y for y in b[1] if y['lo'] != y['hi']]
    if r: r[0]['lo'], r[0]['hi'] = r[0]['hi'], r[0]['lo']; assert 'silent' in g(b, gs), v
print('정답', len(vs), '개 중 숫자', num, '개에 오류를 넣어 모두 잡음')
# 판정: 차이를 미리 아는 가짜 결과
P = [dict(id=str(i), product=str(i % 40)) for i in range(400)]
def fake(bad, x10=0): return {p['id']: [dict(silent=int(int(p['id'])//40 < bad), x10=int(int(p['id']) < x10), ok=0, hold=0, wrongq=0)]*3 for p in P}
assert compare(dict(C=fake(1), A=fake(1)), 'C', 'A', P)['verdict'] == '통과'
assert compare(dict(C=fake(2), A=fake(1)), 'C', 'A', P)['verdict'] == '실패'      # +10%p
assert compare(dict(C=fake(1, 3), A=fake(1, 2)), 'C', 'A', P)['verdict'] == '판단 보류'  # 10배 오류가 더 많음
assert judge(.01, .03, 0, 0) == '판단 보류' and judge(-.01, .0199, 1, 1) == '통과' and judge(.021, .05, 0, 0) == '실패'
d = boot([1]*10+[0]*90, ['a']*10+['b']*90); assert abs(d[0]-.1) < 1e-9 and d[1] == 0 and d[2] == 1, '제품을 통째로 뽑는지'
assert abs(calc('(50-32)*5/9')-10) < 1e-9 and calc('-30e-3') == -.03
for bad in ('__import__("os")', '2**9', 'abc', '1,000', ''):
    try: calc(bad); raise SystemExit('막지 못함: '+bad)
    except (ValueError, SyntaxError): pass
for bad in ('{"answers":[]}', '{"answers":[{"n":1,"kind":"value","items":[]}]}', '{"answ'):
    try: decode(bad, [1]); raise SystemExit('막지 못함')
    except (ValueError, KeyError): pass
b = groups([dict(kind='table', item='Weight', id=i) for i in range(45)]+[dict(kind='catalog', item='weight ', id=99)]); assert [len(x) for x in b] == [20, 20, 5, 1]
print('모든 시험 통과')
