"""사용자가 채운 120개를 수정 전 정답(gold_before.csv)과 맞춰 본다 -> human-review/비교결과.csv. LLM 답과 채점 결과는 읽지 않는다."""
import csv, json, re, sys, unicodedata
from build import H, conv
from score import by_gold, same
sys.stdout.reconfigure(encoding='utf-8')
UNIT = {'%':'pct','%RH':'pct','VAC':'V','VDC':'V','VAC/DC':'V','V':'V','KVAC':'kV','°C':'degC','°F':'degF','°':'deg','dB(A)':'dB','dB':'dB','inch':'in','″':'in','lb':'lbf','lbs':'lbf',
        'mm2':'mm2','CFM':'cfm','RPM':'rpm','rpm':'rpm','hours':'h','oz-in':'ozfin','개':'num','':'num','Ω':'ohm','kΩ':'kohm','MΩ':'Mohm',':1':'num'}
LB_MASS = {'T129'}      # 항목이 무게(Weight)인 lb. 나머지 lb는 하중이다
GEE = {'C050'}          # 500 g / 1 ms: 메모에 충격 가속도라고 적음
def parse(i, kind, text):
    if kind == '보류': return 'abstain', []
    if kind == '규격 코드': return 'code', []
    out = []
    for p in text.split(';'):
        t = unicodedata.normalize('NFKC', p.replace('º','°')).replace('Ω','Ω').strip()
        m = re.fullmatch(r'(-?[\d.,]+)(?:~(-?[\d.,]+))?\s*(.*)', t); u = m[3].replace(' ','')
        num = lambda x: float(x.replace(',','.') if re.fullmatch(r'\d+,\d', x) else x.replace(',',''))
        u = UNIT.get(u.upper() if u.upper() in ('VAC','VDC','VAC/DC','KVAC') else u, u)
        if u == '″' or u == '′′': u = 'in'
        if i in LB_MASS and u == 'lbf': u = 'lb'
        if i in GEE and u == 'g': u = 'gee'
        q, lo = conv(num(m[1]), u); out.append(dict(q=q, lo=lo, hi=conv(num(m[2]), u)[1] if m[2] else lo))
    return ('range' if any(e['lo'] != e['hi'] for e in out) else 'value'), out
if __name__ == '__main__':
    g = {r['id']: r for r in csv.DictReader(open(H/'gold_before.csv', encoding='utf-8'))}
    t = list(csv.reader(open(H/'human-review/정답확인_120개.csv', encoding='utf-8-sig', newline='')))[1:]; rows = []
    for r in t:
        ok = any(same(parse(r[1], r[7], r[8]), x) for x in by_gold(g[r[1]])); rows.append([r[0], r[1], r[3], r[4], r[7], r[8], g[r[1]]['reading'], '같음' if ok else '다름'])
        if not ok: print(*rows[-1], sep=' | ')
    with open(H/'human-review/비교결과.csv','w',encoding='utf-8-sig',newline='') as f: csv.writer(f).writerows([['번호','값 번호','항목','원문','사용자 종류','사용자 읽은 값','수정 전 정답','비교'], *rows])
    n = sum(r[-1] == '같음' for r in rows); print(f'일치 {n}/{len(rows)} = {n/len(rows):.1%}')
