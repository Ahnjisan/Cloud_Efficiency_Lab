"""옮겨 적은 자료(src_*.txt) → values.csv, gold.csv. 규칙 코드(unit_rules)는 쓰지 않고 환산은 pint로 한다."""
import csv, re, sys, unicodedata, collections, json
from pathlib import Path
import pint
sys.stdout.reconfigure(encoding='utf-8')
H = Path(__file__).parent
U = pint.UnitRegistry()
# 정답 읽기에 쓰는 단위 -> (물리량, pint 표현, 기준 단위의 pint 표현)
G = {}
def g(q, base, **m):
    for k, v in m.items(): G[k] = (q, v, base)
g('length','m',mm='mm',cm='cm',m='m')
G['in'] = ('length','inch','m'); g('area','m**2',mm2='mm**2')
g('mass','kg',g='gram',kg='kg',lb='pound',oz='ounce'); g('force','N',N='N',kN='kN',lbf='lbf')
g('voltage','V',V='V',kV='kV',mV='mV'); g('current','A',A='A',mA='mA',kA='kA'); g('power','W',W='W',kW='kW',mW='mW'); g('apparent_power','V*A',VA='V*A')
g('resistance','ohm',ohm='ohm',kohm='kohm',Mohm='Mohm',Gohm='Gohm'); g('inductance','H',mH='mH'); g('frequency','Hz',Hz='Hz',kHz='kHz')
g('time','s',s='s',ms='ms',min='minute',h='hour',year='year'); g('angle','degree',deg='degree',arcmin='arcminute',arcsec='arcsecond')
g('rotation','rpm',rpm='rpm'); g('torque','N*m',Nm='N*m',mNm='mN*m',kgfcm='kgf*cm',ozfin='force_ounce*inch')
g('pressure','Pa',bar='bar',psi='psi',kPa='kPa',MPa='MPa',torr='torr'); g('volume','m**3',cc='cm**3',uL='microliter')
g('flow','m**3/s',cfm='foot**3/minute'); G['m3/h']=('flow','m**3/hour','m**3/s'); G['m3/min']=('flow','m**3/minute','m**3/s'); G['l/min']=('flow','liter/minute','m**3/s')
G['mm/s']=('speed','mm/s','m/s'); G['in/s']=('speed','inch/s','m/s'); G['m/s2']=('acceleration','m/s**2','m/s**2'); g('acceleration','m/s**2',gee='standard_gravity')
G['kg/m']=('linear_density','kg/m','kg/m'); G['lb/ft']=('linear_density','pound/foot','kg/m'); g('viscosity_kin','m**2/s',cSt='centistokes'); G['V/us']=('slew','V/microsecond','V/s'); g('data_rate','bit/s',bps='bit/s')
SPECIAL = {'num':('number','1'),'pct':('ratio','%'),'dB':('level','dB'),'degC':('temperature','degC'),'degF':('temperature','degC'),'mmH2O':('pressure','Pa'),'inH2O':('pressure','Pa')}
def conv(x, u):
    if u in ('num','pct','dB','degC'): return SPECIAL[u][0], x
    if u == 'degF': return 'temperature', (x-32)*5/9
    if u == 'mmH2O': return 'pressure', x*9.80665
    if u == 'inH2O': return 'pressure', x*25.4*9.80665
    q, e, b = G[u]; return q, U.Quantity(x, e).to(b).magnitude
N = r'-?\d+(?:\.\d+)?'
def read(t):
    """손으로 적은 정답 읽기 -> (종류, 원소 목록, 보류 이유)"""
    if t == '=': return 'code', [], ''
    if t.startswith('?'): return 'abstain', [], t[1:]
    out = []
    for p in t.split(' ; '):
        m = re.fullmatch(rf'({N})(?:\.\.({N}))?\s(\S+)', p)
        if not m: raise ValueError('읽을 수 없는 정답: '+t)
        q, lo = conv(float(m[1]), m[3])
        if m[2] is None: out.append({'q': q, 'x': lo})
        else:
            hi = conv(float(m[2]), m[3])[1]
            if lo > hi: raise ValueError('뒤집힌 범위: '+t)
            out.append({'q': q, 'lo': lo, 'hi': hi})
    return ('range' if any('lo' in o for o in out) else 'value'), out, ''
def squash(s):
    s = unicodedata.normalize('NFKC', s.replace('˚','°').replace('º','°'))
    s = s.translate(str.maketrans({'−':'-','–':'-','‐':'-','—':'-','”':'"','“':'"','″':'"','⁄':'/','Ω':'Ω','㏁':'MΩ','≦':'≤','∼':'~','～':'~','…':'...','ﬀ':'ff'}))
    return re.sub(r'[\sᜡᜠ|]+','',s)
def key(item, val, hu): return re.sub(r'\s+','',item).lower(), squash(val+(hu or '')).lower()
def main():
    old = {key(r['항목'],r['원문'],'') for r in csv.DictReader(open(H/'input/시험결과_1029개.csv',encoding='utf-8-sig'))}
    url = {}
    for l in open(H/'raw/fetch.log',encoding='utf-8'):
        p = l.rstrip('\n').split('|')
        if len(p) > 5: url[p[2]] = p[-1]
    full = [l.strip().split('|')[-1] for l in open(H/'candidates.txt',encoding='utf-8') if '|http' in l]
    rows, gold, drop, loose, missing = [], [], [], [], []; seen = {}
    for kind, f, pre in (('table','src_table.txt','T'),('catalog','src_catalog.txt','C')):
        n = 0
        for l in open(H/f,encoding='utf-8'):
            l = l.rstrip('\n')
            if not l or l[0] == '#': continue
            if l[0] == '@':
                grp, prod, pid, lang = l[1:].split(';'); txt = (H/f'raw/pages/{pid}.txt').read_text(encoding='utf-8',errors='replace'); page = squash(txt)
                u = next((x for x in full if x.startswith(url[pid][:75])), url[pid]); continue
            p = [x.strip() for x in l.split(' | ')]
            if len(p) != 4:
                p = [x.strip() for x in re.split(r'\s\|\s{1,2}(?=\S|\|)|\s\|\s\s\|\s', l)]
                m = re.fullmatch(r'(.+?) \| (.+?) \|\s*(.*?)\s*\| (.+)', l); p = list(m.groups())
            item, val, hu, gt = p
            k = key(item, val, hu)
            if k in old: drop.append((prod,item,val,'기존 1,029개에 있음')); continue
            if k in seen: drop.append((prod,item,val,'새 자료 안에서 겹침: '+seen[k])); continue
            seen[k] = prod
            if squash(val) not in page:
                nums = re.findall(r'\d+(?:[.,]\d+)*', unicodedata.normalize('NFKC',val))
                (loose if all(x in page for x in nums) else missing).append((prod,item,val))
            n += 1; i = f'{pre}{n:03d}'
            rows.append(dict(id=i,kind=kind,group=grp,product=prod,item=item,value=val,header_unit=hu,lang='ko' if re.search('[가-힣]',item+val+hu) else 'en',source=u))
            gt, _, al = gt.partition(' || '); t, el, why = read(gt); gold.append(dict(id=i,reading=gt,type=t,elements=json.dumps(el,ensure_ascii=False),abstain_reason=why,alt=json.dumps(read(al)[1]) if al else ''))
    for name, rs in (('values.csv',rows),('gold.csv',gold)):
        with open(H/name,'w',encoding='utf-8',newline='') as fo: w = csv.DictWriter(fo, rs[0].keys(), lineterminator='\n'); w.writeheader(); w.writerows(rs)
    with open(H/'dropped.csv','w',encoding='utf-8',newline='') as fo: w = csv.writer(fo, lineterminator='\n'); w.writerow(['product','item','value','reason']); w.writerows(drop)
    from urllib.parse import urlparse
    for k in ('table','catalog'):
        r = [x for x in rows if x['kind']==k]; d = collections.Counter(re.sub(r'^www\.','',urlparse(x['source']).netloc) for x in r)
        t = collections.Counter(y['type'] for x,y in zip(rows,gold) if x['kind']==k)
        print(k,'값',len(r),'제품',len({x['product'] for x in r}),'제품군',len({x['group'] for x in r}),'출처',len(d),'최다',d.most_common(2),'한국어',sum(x['lang']=='ko' for x in r),dict(t))
    d = collections.Counter(re.sub(r'^www\.','',urlparse(x['source']).netloc) for x in rows); print('전체',len(rows),'제품군',len({x['group'] for x in rows}),'최다 출처',d.most_common(3)); print('뺀 값',len(drop), collections.Counter(x[3][:6] for x in drop))
    print('이어진 문장으로는 못 찾고 숫자만 확인',len(loose)); [print('  ',*x,sep=' | ') for x in loose]; print('숫자도 못 찾음',len(missing)); [print('  !',*x,sep=' | ') for x in missing]
if __name__ == '__main__': main()
