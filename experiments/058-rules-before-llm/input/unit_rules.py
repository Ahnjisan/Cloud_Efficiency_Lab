"""제조업 스펙 값 해석 규칙. 확실한 형식만 코드로 처리하고, 하나라도 모르면 LLM으로 넘긴다."""
import re, unicodedata
from fractions import Fraction
from math import pi

# 기본 단위: 표기 -> (물리량, 기준 단위, 배율, 더하는 값, 접두어 허용)
B = {}
def add(names, q, base, f=1.0, off=0.0, pre=''):
    for n in names.split('|'): B[n] = (q, base, f, off, pre)
SI = 'pnuµmkMG'
add('m','length','m',pre='nuµmck'); add('in|inch|inches|"|”|인치','length','m',.0254); add("ft|'",'length','m',.3048)
add('g','mass','kg',1e-3,pre='mk'); add('lb|lbs','mass','kg',.45359237); add('t|톤','mass','kg',1000)
add('s|sec|초','time','s',pre='nuµm'); add('min|분','time','s',60); add('h|hr|hrs|hours|시간','time','s',3600)
add('V|Vdc|Vac|VDC|VAC|볼트','voltage','V',pre='uµmk'); add('A|Arms','current','A',pre='pnuµmk'); add('W|와트','power','W',pre='uµmkM')
add('VA','apparent_power','VA',pre='kM'); add('Hz','frequency','Hz',pre='kMG'); add('Ω|ohm|ohms|Ohm|옴','resistance','ohm',pre='mkMG')
add('F','capacitance','F',pre='pnuµm'); add('H','inductance','H',pre='nuµm'); add('J','energy','J',pre='mk'); add('Wh','energy','J',3600,pre='k')
add('Ah','charge','C',3600,pre='m'); add('T','flux_density','T',pre='m'); add('dB|db','level','dB'); add('dBA|dB(A)','sound_level','dBA')
add('°C|℃|degC','temperature','degC'); add('°F|℉','temperature','degC',5/9,-160/9)
add('°|deg|도','angle','deg'); add('%|퍼센트','ratio','%'); add('ppm','ratio','%',1e-4)
add('N','force','N',pre='mkM'); add('kgf','force','N',9.80665); add('lbf','force','N',4.4482216152605)
add('Pa','pressure','Pa',pre='mhkMG'); add('bar|bars','pressure','Pa',1e5,pre='m'); add('psi','pressure','Pa',6894.757293168361); add('ksi','pressure','Pa',6894757.293168361)
add('kgf/cm2|kg/cm2|㎏/㎠|kgf/㎠|㎏f/㎠','pressure','Pa',98066.5); add('N/mm2','pressure','Pa',1e6); add('atm','pressure','Pa',101325); add('mmHg','pressure','Pa',133.322387415); add('mmH2O|mmAq','pressure','Pa',9.80665); add('inHg','pressure','Pa',3386.389)
add('Torr','pressure','Pa',133.32236842105263)
add('Nm|N·m|N.m|N-m','torque','N*m',pre='mk'); add('kgf·m|kgf.m|kgf-m','torque','N*m',9.80665); add('kgf·cm|kgf.cm|kgf-cm','torque','N*m',.0980665); add('ft·lbf|ft-lb|ft-lbs|ft.lb|lbf·ft|lb-ft','torque','N*m',1.3558179483314)
add('in-lb|in-lbs|in·lbf|lbf·in|in.lb','torque','N*m',.1129848290276167)
add('rpm|r/min|RPM|min-1|rev/min|1/min','rotation','rpm'); add('r/s|rps','rotation','rpm',60)
add('L|l|리터|ℓ','volume','m3',1e-3,pre='mµu'); add('cc|cm3|㎤','volume','m3',1e-6); add('m3|㎥','volume','m3'); add('mm3','volume','m3',1e-9); add('in3|cu in','volume','m3',1.6387064e-5)
add('L/min|l/min|LPM|lpm|ℓ/min|litres/min','flow','m3/s',1e-3/60,pre='m'); add('L/h|l/h','flow','m3/s',1e-3/3600); add('L/s|l/s','flow','m3/s',1e-3); add('m3/h|㎥/h|m3/hr|CMH','flow','m3/s',1/3600); add('m3/min|㎥/min|CMM','flow','m3/s',1/60); add('CFM|cfm|ft3/min','flow','m3/s',4.719474432e-4)
add('m2|㎡','area','m2'); add('cm2|㎠','area','m2',1e-4); add('mm2|㎟|SQ|sq','area','m2',1e-6); add('in2','area','m2',6.4516e-4)
add('m/s','speed','m/s',pre='cmk'); add('m/min','speed','m/s',1/60); add('mm/min','speed','m/s',1e-3/60); add('km/h','speed','m/s',1/3.6)
add('m/s2','acceleration','m/s2'); add('g/m2','areal_density','kg/m2',1e-3); add('g/cm3|g/㎤|g/cc','density','kg/m3',1000); add('kg/m3','density','kg/m3')
add('kg/m','linear_density','kg/m'); add('g/m','linear_density','kg/m',1e-3)
add('cSt|mm2/s','viscosity_kin','m2/s',1e-6); add('cP|mPa·s','viscosity_dyn','Pa*s',1e-3); add('Pa·s','viscosity_dyn','Pa*s')
add('W/mK|W/m·K|W/(m·K)|W/m.K','thermal_cond','W/(m*K)'); add('K/W|°C/W|℃/W','thermal_res','K/W')
add('lm','luminous_flux','lm',pre='k'); add('lm/W','efficacy','lm/W'); add('lx|lux','illuminance','lx',pre='k'); add('cd','luminous_intensity','cd',pre='m')
add('V/s','slew','V/s'); add('V/µs|V/us','slew','V/s',1e6); add('V/ms','slew','V/s',1e3); add('Ω/km|ohm/km','res_per_len','ohm/m',1e-3); add('pF/m','cap_per_len','F/m',1e-12); add('N/mm','stiffness','N/m',1000)
add('sps|SPS|S/s','sample_rate','1/s',pre='kMG')
add('bit|bits|비트|b','data','bit',pre='kKM'); add('bps|b/s|bit/s','data_rate','bit/s',pre='kMG'); add('Bd|baud','baud','Bd',pre='kM')
add('pcs|pcs.|pc|ea|EA|개|매|본|pieces','count','count')
add('rows|core|cores|심|pole|poles|극|phase|상|pin|pins|핀|teeth|steps|bands|way','count','count')
add('Ncm|N·cm|N.cm','torque','N*m',.01); add('°/s|deg/s','rotation','rpm',1/6); add('cm3/rev|cc/rev|ml/r|cm3/r','displacement','m3/rev',1e-6); add('in3/rev','displacement','m3/rev',1.6387064e-5)
add('%FS|%FSS|%F.S.|% FS','ratio_fs','%FS'); add('L/Min','flow','m3/s',1e-3/60); add('Bar','pressure','Pa',1e5); add('mils','length','m',2.54e-5)
add('psig|psi g','pressure_g','Pa',6894.757293168361); add('psia|psi a','pressure_a','Pa',6894.757293168361); add('barg|bar g','pressure_g','Pa',1e5); add('bara|bar a','pressure_a','Pa',1e5); add('mbar a','pressure_a','Pa',100)
add('kw|KW','power','W',1000); add('KG|Kg|㎏','mass','kg'); add('MM','length','m',1e-3); add('W/K','thermal_cond_abs','W/K'); add('W/cm2','power_density','W/m2',1e4); add('mA/kW','current_per_power','A/W',1e-6)
# 여러 뜻이 있어 단독으로는 처리하지 않는 표기 -> 이유
AMBIG = {'gal':'미국/영국 갤런','gpm':'미국/영국 갤런','GPM':'미국/영국 갤런','hp':'영국/미터 마력','HP':'영국/미터 마력','PS':'미터 마력/전원','oz':'무게/동박 두께','mil':'1/1000인치/각도','B':'바이트 배수 1000/1024','kB':'1000/1024','KB':'1000/1024','MB':'1000/1024','GB':'1000/1024','K':'켈빈/천','C':'섭씨/쿨롱','ton':'톤 종류','kg':'','R':'옴/반지름','Kg/cm':'','pt':'파인트/나사'}
AMBIG.pop('kg'); 
P = {'p':1e-12,'n':1e-9,'u':1e-6,'µ':1e-6,'m':1e-3,'c':1e-2,'h':1e2,'k':1e3,'K':1024,'M':1e6,'G':1e9}
MEM = {'k':1024,'K':1024,'M':1024**2,'G':1024**3}
UNIT = {}
for n,(q,b,f,o,pre) in B.items():
    UNIT[n]=(q,b,f,o)
    for p in pre:
        if p+n not in B: UNIT[p+n]=(q,b,f*(MEM[p] if q=='data' else P[p]),o)
UNIT.pop('mmin',None)

NUM = r'(?:\d{1,3}(?:,\d{3}){2,}(?:\.\d+)?|\d+[ -]\d+/\d+|\d+/\d+|\d+(?:\.\d+)?|\.\d+)'
SGN = r'(?:[-−–+±]\s?)?'
U = '|'.join(sorted(map(re.escape, UNIT), key=len, reverse=True))
QN = re.compile(rf'({SGN})({NUM})\s*({U})?(?![\w°%/·])')
SEP = r'\s*(?:~|∼|〜|\.{2,3}|…|–|—|→|to|부터|에서)\s*'
SEPH = r'\s*(?:~|∼|〜|\.{2,3}|…|–|—|→|to|-)\s*'
QUAL = {'dc':'dc','ac':'ac','Male':'male','Female':'female','nominal':'nom','TA':'ambient','TJ':'junction','SRAM':'sram','FLASH':'flash','EEPROM':'eeprom','DC':'dc','AC':'ac','AC/DC':'ac_dc','max':'max','max.':'max','Max':'max','최대':'max','MAX':'max','min.':'min','Min':'min','최소':'min','최대값':'max','typ':'typ','typ.':'typ','이상':'ge','이하':'le','초과':'gt','미만':'lt','approx.':'approx','약':'approx','nom.':'nom','(max)':'max','(min)':'min','(typ)':'typ','통상':'typ','rms':'rms'}
OPS = {'≥':'ge','≦':'le','Up to ':'le','up to ':'le','(approx.)':'approx','≤':'le','>':'gt','<':'lt','>=':'ge','<=':'le','Ø':'diameter','ø':'diameter','Φ':'diameter','φ':'diameter','⌀':'diameter'}
WORDN = {'single':1,'dual':2,'double':2,'triple':3,'quad':4,'hex':6,'octal':8}
# 단위 환산이 아니라 규격 코드로 보존하는 표기(국제·국가 규격)
CODES = [
 ('metric_thread', r'M\d+(?:\.\d+)?(?:\s?[xX×]\s?\d+(?:\.\d+)?){0,2}(?:\s?mm)?'),
 ('pipe_thread', r'(?:Rc|Rp|R|G|PT|PF|PS|NPTF|NPT|BSPT|BSPP|BSP)\s?\d+(?:[ -]\d+/\d+|/\d+)?(?:\s?(?:"|in|inch))?|\d+(?:[ -]\d+/\d+|/\d+)?\s?(?:"|in|inch)?\s?(?:NPTF|NPT|BSPT|BSPP|BSP|PT|PF)'),
 ('un_thread', r'\d+(?:/\d+)?(?:\")?\s?-\s?\d+(?:\.\d+)?\s?(?:in|NPTF|NPT|BSPT|BSPP|BSP)|(?:#?\d+|\d+/\d+)(?:\s?in)?-\d+\s?(?:UNC|UNF|UNEF|UN)'),
 ('nominal_pipe', r'(?:DN|NPS|NB|PN)\s?\d+(?:/\d+)?'), ('nominal_a', r'\d+A'),
 ('ip', r'IP\s?[0-6X][0-9X]K?'), ('awg', r'(?:AWG\s?\d+|\d+(?:/0)?\s?AWG)'), ('schedule', r'(?:SCH|Sch)\.?\s?\d+S?'),
 ('hardness', r'(?:HRC|HRB|HV|HB|HS)\s?\d+(?:\s?[-~]\s?\d+)?|\d+(?:\s?[-~]\s?\d+)?\s?(?:HRC|HRB|HV|HB)|(?:[Ss]hore\s?[AD]?\s?\d+|\d+\s?(?:[Ss]hore\s?[AD]?|ShA|ShD))'),
 ('bolt_grade', r'(?:Grade\s)?(?:4\.6|4\.8|5\.6|5\.8|6\.8|8\.8|9\.8|10\.9|12\.9)'), ('stainless_grade', r'(?:A[1245](?:-\d{2})?)'),
 ('standard', r'(?:DIN|ISO|KS|JIS|ANSI|ASTM|EN|IEC|SAE|BS|UL)(?:[ /](?:DIN|ISO|EN|IEC))*(?:\s[A-Z])?\s?\d[\w.\-/ ]*'),
 ('fit', r'[a-zA-Z]{1,2}\d{1,2}'),
]
def norm(s):
    s = re.sub(r'(?<=\d)([½¼¾])',r' \1',s).translate(str.maketrans('～（）＋，：','~()+,:'))
    s = s.replace('㎜','mm').replace('㎝','cm').replace('㎞','km').replace('㎏','kg').replace('㎾','kW').replace('㎐','Hz').replace('㎒','MHz').replace('㎑','kHz').replace('㎷','mV').replace('㎂','µA').replace('㎃','mA').replace('㎌','µF').replace('㎫','MPa').replace('㎪','kPa').replace('Ω','Ω').replace('μ','µ')
    s = s.replace('²','2').replace('³','3').replace('⁻¹','-1').replace('×','x').replace('−','-').replace('½','1/2').replace('¼','1/4').replace('¾','3/4').replace('⋅','·').replace('''’''',"'").replace('º','°')
    return re.sub(r'\s+',' ',s).strip()
def tonum(t):
    t=t.replace(',','')
    m=re.fullmatch(r'(\d+)[ -](\d+)/(\d+)',t)
    if m: return int(m[1])+int(m[2])/int(m[3])
    return float(Fraction(t)) if '/' in t else float(t)
INCH={'in','inch','inches','"','”','인치','ft',"'"}
class Give(Exception): pass
def one(sg,num,un,spec=None):
    """숫자+단위 -> 기준 단위"""
    if '/' in num and un not in INCH: raise Give('a/b: 분수인지 두 값인지 모름')
    v=tonum(num); neg=sg.strip() in('-','−','–')
    if un is None: return dict(q='number',unit='1',value=-v if neg else v, raw_unit='')
    q,b,f,o=UNIT[un]; x=(-v if neg else v)*f+o
    r=dict(q=q,unit=b,value=x,raw_unit=un)
    return r
def strip_qual(s):
    """앞뒤 한정어(DC, 최대 등)와 비교 기호 분리"""
    qs=[]; ch=True
    while ch:
        ch=False
        for k in sorted(QUAL,key=len,reverse=True):
            if re.search(rf'(?:^|[\s\d\w%]){re.escape(k)}$',s) and s!=k and (s[-len(k)-1]==' ' or not k.isascii()): s=s[:-len(k)].strip(); qs.append(QUAL[k]); ch=True; break
            if s.startswith(k+' '): s=s[len(k):].strip(); qs.append(QUAL[k]); ch=True; break
        for k in sorted(OPS,key=len,reverse=True):
            if s.startswith(k): s=s[len(k):].strip(); qs.append(OPS[k]); ch=True; break
    return s,qs
def atom(s):
    """한 덩어리: 단일값, 범위, ±값"""
    s,qs=strip_qual(s.strip())
    sc=re.fullmatch(rf'({SGN})({NUM})\s*({U})',s)
    m=None if sc else re.fullmatch(rf'({SGN})({NUM})\s*({U})?{SEPH}({SGN})({NUM})\s*({U})?',s)
    if m and not re.fullmatch(NUM,s):
        a,n1,u1,b,n2,u2=m.groups(); sep=s[m.end(3) if u1 else m.end(2):m.start(4)].strip()
        if sep=='-' and u2 is None and u1 is None: raise Give('숫자-숫자: 범위인지 코드인지 모름')
        if a.strip()=='+' and sep=='-': raise Give('+a -b 공차')
        if a.strip()=='±':          # ±1.5...16V: 양·음 전원 범위
            if b.strip() or (u1 or u2) is None: raise Give('± 범위')
            x,y=one('',n1,u1 or u2),one('',n2,u2 or u1)
            if x['q']!=y['q'] or x['value']>y['value']: raise Give('± 범위')
            return dict(kind='pm_range',q=x['q'],unit=x['unit'],lo=x['value'],hi=y['value'],qual=qs,raw_unit=[u1 or u2,u2 or u1])
        if u1 is None: u1=u2
        elif u2 is None: raise Give('뒤쪽 단위 없음')
        x,y=one(a,n1,u1),one(b,n2,u2)
        if x['q']!=y['q']: raise Give('양쪽 물리량 다름')
        if x['value']>y['value'] and x['q']!='level': raise Give('범위 앞뒤가 뒤집힘')
        return dict(kind='range',q=x['q'],unit=x['unit'],lo=x['value'],hi=y['value'],qual=qs,raw_unit=[x['raw_unit'],y['raw_unit']])
    m=re.fullmatch(rf'({SGN})({NUM})\s*({U})?',s)
    if m:
        r=one(*m.groups())
        if m[1].strip()=='±':
            if r['q']=='temperature' and r['raw_unit'] in('°F','℉'): raise Give('화씨 온도 차이')
            return dict(kind='plusminus',q=r['q'],unit=r['unit'],lo=-r['value'],hi=r['value'],qual=qs,raw_unit=r['raw_unit'])
        return dict(kind='scalar',qual=qs,**r)
    if s.lower() in WORDN: return dict(kind='scalar',q='number',unit='1',value=WORDN[s.lower()],raw_unit='',qual=qs)
    m=re.fullmatch(rf'({SGN})({NUM})\s*([^\d\s]\S*)',s)
    if m and m[3] in AMBIG: raise Give('뜻이 여러 개인 단위 '+m[3]+' ('+AMBIG[m[3]]+')')
    if m: raise Give('모르는 단위 '+m[3])
    raise Give('모르는 형식')
EXPECT=[(r'frequency|주파수|대역폭|bandwidth',{'frequency'}),(r'temperature|온도|温度',{'temperature'}),(r'pressure|압력|圧力',{'pressure','pressure_g','pressure_a'}),(r'voltage|전압|vcc',{'voltage'}),(r'current(?!.*torque)|전류',{'current'}),
 (r'torque|토크',{'torque'}),(r'load|force|thrust|하중',{'force','mass'}),(r'mass|weight|무게|중량',{'mass'}),(r'cross sectional|면적|area',{'area'}),(r'flow',{'flow'}),
 (r'diameter|dia\.|length|width|height(?!.*tol)|depth|thickness|pitch(?!.*angle)|stroke|\\bbore|size$|길이|지름|두께|내경|외경|호스 크기',{'length'}),(r'speed|rpm',{'rotation','speed','frequency'}),
 (r'angle|각도',{'angle'}),(r'\bpower\b(?!.*(supply|voltage))|전력',{'power','apparent_power'}),(r'resistance|저항',{'resistance','res_per_len','thermal_res'}),(r'\btime\b|시간',{'time'})]
COUNTISH=r'number|개수|\bno\b|phase|count|rows|teeth|poles|gravity|ratio|factor|비율|비트|채널|channels|quantity|class|pieces|수$|loops'
MEMSPEC=r'memory|메모리|\bram\b|flash|eeprom|rom\b'
def gate(spec,p):
    n=spec.lower()
    if p['raw_unit']=='A' and not re.search(r'current|전류|電流|amp|output|출력|input|입력',n): raise Give('A: 암페어인지 호칭인지 모름')
    if re.search('tolerance|공차|accuracy|정확도',n) and p['q'] in('ratio','length','ratio_fs'): return
    if p['q']=='number':
        if p.get('unit')=='words': return
        if not re.search(COUNTISH,n): raise Give('단위 없음')
        return
    for pat,qs in EXPECT:
        if re.search(pat,n):
            if p['q'] not in qs: raise Give('항목과 물리량이 다름')
            return
def parse(raw, spec=''):
    r=parse0(raw,spec)
    if r['status']=='ok':
        try:
            for p in r['parts']: gate(spec,p)
        except Give as e: return dict(status='llm',why=str(e))
    if r['status']=='code' and r['code']=='standard' and re.search('thread|connect',spec.lower()): return dict(status='llm',why='규격 혼동')
    return r
def parse0(raw, spec=''):
    s=norm(raw)
    if s in('','-','–','N/A','n/a','해당 없음'): return dict(status='missing')
    m=re.fullmatch(r'(?:Straight\s)?(.+?)\s(Male|Female|F-F|M-F|M-M)',s); gender=m and m[2]
    if gender: s0,s=s,m[1]
    if re.search(r'nominal|호칭',spec.lower()) and re.fullmatch(r'\d+A',s): return dict(status='code',code='nominal_a',text=s)
    for name,pat in CODES:
        if name in('nominal_a','fit','bolt_grade','stainless_grade') : continue   # 다른 뜻과 겹침: 아래 문맥 규칙에서만
        if re.fullmatch(pat,s): return dict(status='code',code=name,text=s)
    ctx=spec.lower()
    if re.search(r'grade|강도|등급',ctx):
        for name in('bolt_grade','stainless_grade'):
            if re.fullmatch(dict(CODES)[name],s): return dict(status='code',code=name,text=s)
    # 개수 항목의 k, M은 1000배. 메모리 항목은 1024일 수 있어 여기 넣지 않는다
    m=re.fullmatch(rf'({NUM})\s?([kKM])',s)
    if m and re.search(r'number of|개수|횟수|cycles',ctx): return dict(status='ok',parts=[dict(kind='scalar',q='number',unit='1',value=tonum(m[1])*{'k':1e3,'K':1e3,'M':1e6}[m[2]],raw_unit=m[2],qual=[])])
    m=re.fullmatch(r'(\d+(?:\.\d+)?)\s?([kKMG]?)B(?:\s?\((\d+(?:\.\d+)?)\s?([kKM]?)\s?[xX]\s?(\d+)\))?(?:\s(SRAM|FLASH|EEPROM|Flash))?',s)
    if m and re.search(MEMSPEC,ctx):
        v=float(m[1])*MEM.get(m[2],1)*8
        if m[3]:
            w=float(m[3])*MEM.get(m[4],1)*int(m[5])
            if abs(w/v-1)>.03: return dict(status='llm',why='용량과 구성이 안 맞음')
            v=w
        return dict(status='ok',parts=[dict(kind='scalar',q='data',unit='bit',value=v,raw_unit=m[2]+'B',qual=[m[6].lower()] if m[6] else [],checked=bool(m[3]))])
    # 메모리 구성: 단어 수 x 비트 폭
    m=re.fullmatch(r'(\d+)\s?([kKM]?)\s?[xX]\s?(\d+)\s?(?:bit|b)?',s)
    if m and re.search(r'organi[sz]ation|eeprom|메모리 구성|ram 크기|memory$',ctx):
        w=int(m[1])*MEM.get(m[2],1); return dict(status='ok',layout='memory',parts=[dict(kind='scalar',q='number',unit='words',value=w,raw_unit=m[2],qual=[]),dict(kind='scalar',q='data',unit='bit',value=int(m[3]),raw_unit='bit',qual=[])])
    s=re.sub(r'^(?:between|from)\s(.+?)\s(?:and|to)\s(.+)$',r'\1 ~ \2',s)
    s=re.sub(r'\s(?:at|@)\s',' @ ',s)
    m=re.fullmatch(rf'({NUM}(?:,\s{NUM})+)\s?({U})',s)
    if m: s=', '.join(t+m[2] for t in re.split(r',\s',m[1]))
    s=re.sub(r'(,\s.+?)\sand\s',r'\1, ',s)
    try:
        # 조건: "0.18V @ 200mA"
        if s.count('@')==1:
            a,b=s.split('@'); p=atom(a); p['at']=atom(b); return dict(status='ok',parts=[p])
        # 괄호: 같은 물리량이면 다른 단위 병기(서로 검산), 다른 물리량이면 조건
        m=re.fullmatch(r'(.+?)\s*[\(\[{]([^()\[\]{}]+)[\)\]}]',s)
        if m and not (s.endswith('(A)') ):
            p=atom(m[1]); inn=m[2].strip()
            if inn in QUAL or inn.strip('()') in QUAL: inn=inn.strip('()'); p['qual'].append(QUAL[inn]); return dict(status='ok',parts=[p])
            if inn in('통상',): p['qual'].append('typ'); return dict(status='ok',parts=[p])
            if inn in('스위치',): p['qual'].append('switch'); return dict(status='ok',parts=[p])
            c=atom(inn)
            if c['q'].split('_')[0]==p['q'].split('_')[0]=='pressure' or c['q']==p['q']:
                if c['kind']!=p['kind']: raise Give('병기 값 모양이 다름')
                f=lambda d:[d[k] for k in('value','lo','hi') if k in d]
                for x,y in zip(f(p),f(c)):
                    if abs(x-y)>max(.03*max(abs(x),abs(y)),1.0 if p['q']=='temperature' else 0): raise Give('병기한 두 값이 서로 안 맞음')
                p['checked']=True; return dict(status='ok',parts=[p])
            if c['q']=='number': raise Give('괄호 안 단위 없음')
            p['at']=c; return dict(status='ok',parts=[p])
        # 치수: 50 x 30 x 2 mm
        if re.search(r'(?<=[\d\w"])\s?[xX]\s?(?=[\dØ])',s) and re.match(r'[\dØø]',s):
            xs=[t.strip() for t in re.split(r'\s?[xX]\s?',s)]
            ps=[atom(t) for t in xs]; us={p['raw_unit'] if isinstance(p['raw_unit'],str) else '?' for p in ps}-{''}
            if len(us)!=1 or '?' in us or any(p['kind']!='scalar' for p in ps): raise Give('치수 단위가 하나로 안 정해짐')
            u=us.pop()
            if UNIT[u][0]!='length': raise Give('길이가 아닌 곱')
            for i,t in enumerate(xs):
                if ps[i]['raw_unit']=='': ps[i]=atom(t+u)
            return dict(status='ok',parts=ps,layout='dims')
        # 나열: "1.8V, 2.5V, 3.3V"
        if re.search(r'[,;]\s',s) or ('/' in s and re.fullmatch(rf'{NUM}\s*(?:{U})(?:\s?/\s?{NUM}\s*(?:{U}))+',s)):
            ps=[atom(t) for t in (re.split(r'[,;]\s',s) if re.search(r'[,;]\s',s) else s.split('/'))]
            if len({p['q'] for p in ps})!=1: raise Give('나열 값의 물리량이 다름')
            return dict(status='ok',parts=ps,layout='list')
        p=atom(s)
        if re.fullmatch(r'0,\d+|\d+,\d{1,2}(\D.*)?',s): raise Give('쉼표 소수')
        return dict(status='ok',parts=[p])
    except Give as e: return dict(status='llm',why=str(e))
    except (ZeroDivisionError,ValueError) as e: return dict(status='llm',why='숫자 오류')
