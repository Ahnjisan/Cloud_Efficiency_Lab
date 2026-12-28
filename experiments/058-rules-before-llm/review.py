"""사용자 확인용 표(무작위 120개, 시드 58). 내 정답은 넣지 않는다. 이미 있으면 덮어쓰지 않는다."""
import csv, random, sys
from pathlib import Path
sys.stdout.reconfigure(encoding='utf-8')
H = Path(__file__).parent; o = H/'human-review'; o.mkdir(exist_ok=True); f = o/'정답확인_120개.csv'
if f.exists(): sys.exit('이미 있음: '+str(f))
v = list(csv.DictReader(open(H/'values.csv',encoding='utf-8')))
s = random.Random(58).sample(v, 120)
safe = lambda x: ("'"+x) if x[:1] in '=+-@' else x      # 엑셀이 식이나 숫자로 바꾸지 않게 한다
with open(f,'w',encoding='utf-8-sig',newline='') as fo:
    w = csv.writer(fo)
    w.writerow(['번호','값 번호','제품','항목','원문','표 머리글 단위','출처','종류(값/범위/규격 코드/보류)','읽은 값(숫자와 단위)','메모'])
    for i, r in enumerate(s, 1): w.writerow([i, r['id'], r['product'], safe(r['item']), safe(r['value']), r['header_unit'], r['source'], '', '', ''])
print(len(s), sum(r['kind']=='table' for r in s), '표 /', sum(r['kind']=='catalog' for r in s), '카탈로그')
