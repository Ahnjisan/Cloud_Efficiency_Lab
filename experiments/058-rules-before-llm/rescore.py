"""사용자 확인 뒤의 정답으로 채점만 다시 한다(LLM 호출 없음). gold_before.csv + corrections.csv -> gold.csv, results/
수정 전: results/before-review/(그대로 보관) · 사용자: 120개 안에서 다른 것만 고침 · 둘다인정: 수정 전 답과 수정 후 답을 모두 맞게 봄
마지막에 '같은 기준을 전체에' 적용한 정답을 gold.csv와 results/에 남긴다. 이것이 수정 후 판정이다."""
import csv, json, shutil, subprocess, sys
from build import H, read
sys.stdout.reconfigure(encoding='utf-8')
old = list(csv.DictReader(open(H/'gold_before.csv', encoding='utf-8'))); fix = {r['id']: r for r in csv.DictReader(open(H/'corrections.csv', encoding='utf-8'))}
R = H/'results'; B = R/'before-review'
if not B.exists(): B.mkdir(); [shutil.copy(R/f, B/f) for f in ('summary.json','answers.csv','wrong.csv','posthoc.json')]
def write(mode):
    out = []
    for r in old:
        r = dict(r); f = fix.get(r['id'])
        if f and (mode != '사용자' or f['scope'] == '사용자'):
            t, el, why = read(f['after']); prev = r['elements'], r['type']
            r.update(reading=f['after'], type=t, elements=json.dumps(el, ensure_ascii=False), abstain_reason=why, alt=prev[0] if mode == '둘다인정' else '')
        out.append(r)
    with open(H/'gold.csv','w',encoding='utf-8',newline='') as fo: w = csv.DictWriter(fo, out[0].keys(), lineterminator='\n'); w.writeheader(); w.writerows(out)
run = lambda f: subprocess.run([sys.executable, '-X', 'utf8', H/f], check=True)
for mode, name in (('사용자','user-only'), ('둘다인정','either'), ('전체','')):
    write(mode); run('analyze.py'); run('verify.py') if mode != '둘다인정' else None      # verify.py의 대체 정답은 종류가 같은 것만 다룬다
    if name: (R/name).mkdir(exist_ok=True); shutil.copy(R/'summary.json', R/name/'summary.json')
run('posthoc.py')
