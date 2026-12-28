"""candidates.txt + 받은 기록 → candidates.csv(사용/건너뜀과 이유)"""
import csv, re, sys, collections
from pathlib import Path
from urllib.parse import urlparse
sys.stdout.reconfigure(encoding='utf-8')
H = Path(__file__).parent
R = {}
def r(why, *k):
    for x in k: R[x] = why
r('이용 조건이 자동 수집을 막음','honeywell','cdn.shopify','farnell','ferguson','fimer','avl','invt','pimoroni','abb.com','corsair','pentair','bannerengineering','dabpumps','nrbbearings')
r('자동 접근이 막혀 이용 조건을 읽지 못함. 보수적으로 뺌','rs-online','rsdelivers')
r('robots.txt가 막음','zoro.','komachine','s3.amazonaws','promo.parker','baumer','designworldonline','robotshop','misumi','11st')
r('접속 거절(403)','arrow.com','globalspec','grundfos'); r('스크립트 없이는 내용이 없음','mcmaster')
r('robots.txt를 확인할 수 없음','ftp.festo','ussignal'); r('받은 내용이 비어 있거나 제품 사양이 없음','discreteautomation','sciket','tequipment','medias','b283bf84dc','77d0c3f319','a67717160c','77cb263cc1','76b8169593','985d5fb61d','f695a417a9')
r('PDF가 그림이라 글자를 읽을 수 없음','46e082059d','37067cde6f'); r('주소가 없어짐(404/400)','ricelake','eleparts','recom')
r('숫자가 있는 사양 항목이 5개 미만이거나 항목/값 표가 아님','d039f1bcdc','8988824b9d','98f51b80b4','357b0ac1fc','c9e2d3640b','fc36bc7f9c','06aa28b14a','5096ea3620','ef48c6dff9')
r('여러 모델이 한 표에 섞여 항목과 값의 짝을 확정하기 어려움','37d0f07811'); r('같은 출처가 이 칸에 이미 있음','0be75ce71c','b536baafc8')
r('같은 출처가 이 칸에 이미 있음','d0b21bb5f5','b8d0012280','4950e2a7c6','92d22b96a9'); r('받은 내용에 제품 사양이 없음(목록 화면)','118591bc82','cbb3dbda15')
r('PDF라서 카탈로그인데 그 칸은 이미 2개를 골랐음','02ede90ec0','622c9a643d'); r('CUI와 Same Sky는 같은 회사라 같은 출처','6ef28b05ba')
used = {l[1:].split(';')[2] for f in ('src_table.txt','src_catalog.txt') for l in open(H/f,encoding='utf-8') if l[0]=='@'}
log = {}
for l in open(H/'raw/fetch.log',encoding='utf-8'):
    p = l.rstrip('\n').split('|')
    if len(p) > 5: log[(p[0], p[-1][:75])] = (p[2], p[3])
rows = []; n = collections.Counter(); todo = []
L = [l.strip().split('|',2) for l in open(H/'candidates.txt',encoding='utf-8') if '|http' in l]
total = collections.Counter(c for c,_,u in L if (log.get((c,u[:75])) or ('',''))[0] in used)
for c, rank, u in L:
    pid, st = log.get((c,u[:75]), ('','받지 않음'))
    if pid in used: n[c] += 1; rows.append([c,rank,u,'사용','']); continue
    why = R.get(pid) or next((v for k,v in R.items() if k in urlparse(u).netloc), None)
    if not why and total[c] >= 2 and n[c] >= 2: why = '앞 순위에서 2개를 이미 고름'
    if not why and st.startswith(('HTTPError','robots')): why = '받지 못함: '+st
    if not why: todo.append((c,rank,pid,st,u)); why = '?'
    rows.append([c,rank,u,'건너뜀',why])
with open(H/'candidates.csv','w',encoding='utf-8',newline='') as f:
    w = csv.writer(f, lineterminator='\n'); w.writerow(['cell','rank','url','decision','reason']); w.writerows(rows)
print(len(rows), collections.Counter(r[3] for r in rows)); print({c: n[c] for c in sorted({x[0] for x in L})}); [print(*t,sep=' | ') for t in todo]
