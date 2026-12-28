"""Haiku 5.5 호출. 비용 상한 확인, 원문·토큰·시간 저장, 끊기면 이어서 실행."""
import json, os, re, sys, time, threading, ast, operator
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import anthropic
H = Path(__file__).parent; MODEL = 'claude-haiku-5-5'; CAP = 2.0; MAXTOK = 8000
PRICE = dict(input_tokens=.10, cache_creation_input_tokens=.125, cache_read_input_tokens=.01, output_tokens=.50)  # USD / 100만 토큰
SYSTEM = (H/'prompt.txt').read_text(encoding='utf-8')
QS = [x.split()[0] for x in re.sub(r'\((?!m\*K)[^()]*(?:\([^()]*\)[^()]*)*\)', '', SYSTEM.split('# quantities and base units\n')[1].split('\n')[0]).split('; ')]
O = lambda **p: dict(type='object', properties=p, required=list(p), additionalProperties=False)
S = dict(type='string')
SCHEMA = O(answers=dict(type='array', items=O(n=dict(type='integer'), kind=dict(type='string', enum=['value','range','code','abstain']),
      items=dict(type='array', items=O(quantity=dict(type='string', enum=QS), lo=S, hi=S)))))
def key():
    k = os.environ.get('ANTHROPIC_API_KEY')
    if not k and os.name == 'nt':
        import winreg
        try: k = winreg.QueryValueEx(winreg.OpenKey(winreg.HKEY_CURRENT_USER, 'Environment'), 'ANTHROPIC_API_KEY')[0]
        except OSError: pass
    if not k: sys.exit('키: 없음')
    return k
_c = None
def client():
    global _c
    if _c is None: _c = anthropic.Anthropic(api_key=key(), max_retries=0, timeout=120)
    return _c
def price(u): return sum((u.get(k) or 0)*v for k, v in PRICE.items())/1e6
def logs(): return list((H/'runs').glob('*.jsonl')) + list((H/'raw/tune').glob('*.jsonl'))
def spent(): return sum(json.loads(l).get('cost', 0) for f in logs() for l in open(f, encoding='utf-8'))
OPS = {ast.Add: operator.add, ast.Sub: operator.sub, ast.Mult: operator.mul, ast.Div: operator.truediv}
def calc(s):
    """숫자와 사칙연산만 허용하는 계산기"""
    def f(n):
        if isinstance(n, ast.Constant) and type(n.value) in (int, float): return n.value
        if isinstance(n, ast.BinOp) and type(n.op) in OPS: return OPS[type(n.op)](f(n.left), f(n.right))
        if isinstance(n, ast.UnaryOp) and isinstance(n.op, (ast.USub, ast.UAdd)): return -f(n.operand) if isinstance(n.op, ast.USub) else f(n.operand)
        raise ValueError('허용하지 않는 식')
    if not re.fullmatch(r'[\d+\-*/().eE\s]+', s) or '**' in s or '//' in s: raise ValueError('식 형식: '+s[:40])
    return float(f(ast.parse(s.strip(), mode='eval').body))
def decode(text, ns):
    """응답 글 -> {n: (kind, [{q, lo, hi}])}. 형식이 틀리면 예외(한 번만 다시 부른다)"""
    a = json.loads(text)['answers']; out = {}
    for x in a:
        if x['n'] in out: raise ValueError('번호가 겹침')
        el = [dict(q=i['quantity'], lo=calc(i['lo']), hi=calc(i['hi']) if i['hi'].strip() else calc(i['lo'])) for i in x['items']]
        if x['kind'] in ('code','abstain'): el = []
        elif not el: raise ValueError('값이 비어 있음')
        out[x['n']] = (x['kind'], el)
    if set(out) != set(ns): raise ValueError('번호가 맞지 않음')
    return out
def ask(vals):
    user = json.dumps([dict(n=i+1, item=v['item'], value=v['value'], header_unit=v['header_unit']) for i, v in enumerate(vals)], ensure_ascii=False)
    t = time.perf_counter()
    r = client().messages.create(model=MODEL, max_tokens=MAXTOK, system=[dict(type='text', text=SYSTEM, cache_control=dict(type='ephemeral'))],
        messages=[dict(role='user', content=user)], output_config=dict(format=dict(type='json_schema', schema=SCHEMA)))
    dt = time.perf_counter()-t; u = r.usage.model_dump(); u = {k: u.get(k) or 0 for k in PRICE}
    return dict(sec=round(dt, 3), usage=u, cost=price(u), stop=r.stop_reason, model=r.model, text=''.join(b.text for b in r.content if b.type == 'text'))
def run(batches, path, workers=8):
    """batches: [[값, ...]]. 한 줄 = 호출 1번(재시도도 한 줄)."""
    path.parent.mkdir(parents=True, exist_ok=True); lock = threading.Lock(); stop = threading.Event(); state = dict(c=spent(), hold=0)
    have = {}
    if path.exists():
        for l in open(path, encoding='utf-8'): d = json.loads(l); have.setdefault(d['batch'], []).append(d)
    fo = open(path, 'a', encoding='utf-8', newline='\n')
    def one(i):
        vals = batches[i]; past = [d for d in have.get(i, []) if d.get('text') is not None]; net = 0
        if any(d['ok'] for d in past) or len(past) >= 2: return
        attempt = len(past)
        while attempt < 2 and not stop.is_set():
            hold = MAXTOK*PRICE['output_tokens']/1e6 + .001
            with lock:
                if state['c']+state['hold']+hold > CAP: stop.set(); print('비용 상한에 걸려 멈춤'); return
                state['hold'] += hold
            d = dict(batch=i, attempt=attempt, ids=[v['id'] for v in vals], at=time.strftime('%H:%M:%S'))
            try:
                d.update(ask(vals))
                try: decode(d['text'], range(1, len(vals)+1)); d['ok'] = True
                except Exception as e: d.update(ok=False, err=str(e)[:200])
                attempt += 1
            except anthropic.APIError as e:
                net += 1; d.update(ok=False, text=None, cost=0, err=type(e).__name__+' '+str(getattr(e, 'status_code', '')))
            with lock:
                state['hold'] -= hold; state['c'] += d['cost']; fo.write(json.dumps(d, ensure_ascii=False)+'\n'); fo.flush()
            if d['ok']: return
            if d['text'] is None:
                if net >= 3: stop.set(); print('API 오류 3번:', d['err']); return
                time.sleep(3*net)
    t = time.time()
    with ThreadPoolExecutor(workers) as ex: list(ex.map(one, range(len(batches))))
    fo.close(); print(path.name, '호출 묶음', len(batches), f'{time.time()-t:.0f}s 누적 {spent():.4f} USD', '중단' if stop.is_set() else '')
    return not stop.is_set()
def answers(path):
    """기록 -> {값 번호: (kind, 원소)}. 끝내 형식이 틀리면 보류"""
    out = {}
    for l in open(path, encoding='utf-8'):
        d = json.loads(l)
        if d.get('text') is None: continue
        if d['ok']:
            a = decode(d['text'], range(1, len(d['ids'])+1))
            for n, i in enumerate(d['ids'], 1): out[i] = a[n]
        else:
            for i in d['ids']: out.setdefault(i, ('abstain', []))
    return out
if __name__ == '__main__':
    print('키:', '있음' if key() else '없음'); print(len(QS), QS)
    ok = run([[dict(id='ping', item='Weight', value='2 lb', header_unit='')]], H/'raw/tune/ping.jsonl', 1)
    d = json.loads(open(H/'raw/tune/ping.jsonl', encoding='utf-8').read().splitlines()[-1]); print({k: d.get(k) for k in ('ok','err','text','usage','cost','sec','model','stop')})
