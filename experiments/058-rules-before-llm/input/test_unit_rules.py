"""python3 test_unit_rules.py : 과거 오답이 다시 통과하지 않는지 확인"""
from unit_rules import parse
def val(v,s): r=parse(v,s); return r['parts'][0] if r['status']=='ok' else r['status']
LLM=[('0,128 kg','Mass'),('12/11','Number of inputs/outputs'),('5/2','Number of Ports'),('30/36 rpm','Speed'),('1.0','Normal Pressure'),('3/8','R(PT)'),('+5% -10%','Wattage tolerance'),('10A','규격'),('2,000 psi','Pressure'),('5 gpm','Flow'),('3 hp','Power')]
for v,s in LLM: assert parse(v,s)['status']=='llm',(v,s)
near=lambda a,b:abs(a-b)<=1e-9*max(1,abs(b))
assert near(val('83.3MHz','Frequency')['value'],83.3e6); assert near(val('250mA','전류 - 출력')['value'],.25)
assert near(val('1 1/4in','Outside Diameter')['value'],.03175); assert near(val('7.0 kgf-cm','Torque')['value'],.6864655)
r=val('–53 ~ 148°C(–65 ~ 300°F)','온도 범위'); assert (r['lo'],r['hi'],r['checked'])==(-53,148,True)
assert parse('100 bar (10 psi)','Pressure')['status']=='llm'      # 병기한 두 값이 안 맞음
assert val('4KB(4K x 8)','프로그램 메모리 크기')['value']==32768; assert parse('4KB(8K x 8)','프로그램 메모리 크기')['status']=='llm'
assert parse('10A','Nominal Inner Dia.')['code']=='nominal_a'; assert val('10A','Output current')['value']==10
assert val('Bandwidth 1'.split()[1]+'MHz','Bandwidth')['value']==1e6
print('통과')
