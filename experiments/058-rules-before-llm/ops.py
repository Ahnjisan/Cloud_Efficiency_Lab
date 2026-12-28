"""3단계: PostgreSQL 작업 표 + 작업자 + 가짜 LLM 서버. 값 1만 건은 합성이다. LLM을 부르지 않는다.

  python ops.py up            전용 컨테이너 시작(메모리 512MB)
  python ops.py test <이름>   시험 하나(이름별로 스키마가 달라 서로 섞이지 않는다)
  python ops.py down          이 컨테이너만 삭제

작업의 뜻: 값 하나 = 작업 하나. 작업자는 최대 20개를 묶어 한 번 부른다.
- 가져오기: FOR UPDATE SKIP LOCKED + 임대 시간. 작업자가 죽으면 임대가 끝난 뒤 다른 작업자가 가져간다.
- 한도: 부르기 직전에 그날의 사용량을 1 늘린다. 한도에 닿으면 늘지 않으므로 부르지 않는다. 죽어도 쓴 횟수는 남는다.
- 저장: 결과 저장과 작업 완료를 한 트랜잭션으로 묶는다. 결과는 입력 키가 기본 키라 두 번 들어가지 않는다.
- 하루는 '가상의 날짜'다. 할 일이 남았는데 한도에 닿으면 시험 코드가 다음 날로 넘긴다.
"""
import collections, hashlib, json, multiprocessing as mp, os, random, subprocess, sys, threading, time, urllib.error, urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
import psycopg
sys.stdout.reconfigure(encoding='utf-8')
H = Path(__file__).parent; NAME = 'lab058-pg'; PORT = 55858; N = 10000; BATCH = 20
DSN = f'host=127.0.0.1 port={PORT} user=postgres dbname=postgres'   # 로컬 전용, 비밀번호 없음(trust)
SPEED = 100          # 기록한 응답 시간을 100분의 1로 줄여 기다린다
LEASE = 2.0          # 임대 시간(초)
MAXTRY = 5           # 재시도 상한
def docker(*a): return subprocess.run(['docker', *a], capture_output=True, text=True)
def up():
    r = docker('run', '-d', '--name', NAME, '--memory', '512m', '--cpus', '2', '-p', f'127.0.0.1:{PORT}:5432', '-e', 'POSTGRES_HOST_AUTH_METHOD=trust', 'postgres:16')
    if r.returncode: sys.exit(r.stderr[:300])
    for _ in range(60):
        try: psycopg.connect(DSN, connect_timeout=2).close(); print('준비됨'); return
        except psycopg.OperationalError: time.sleep(.5)
    sys.exit('시작하지 못함')
DDL = """
DROP SCHEMA IF EXISTS {s} CASCADE; CREATE SCHEMA {s}; SET search_path={s};
CREATE TABLE job(key text PRIMARY KEY, item text, value text, state text NOT NULL DEFAULT 'todo', tries int NOT NULL DEFAULT 0, lease timestamptz, next_at timestamptz NOT NULL DEFAULT now(), owner text, err text);
CREATE INDEX ON job(state, next_at);
CREATE TABLE result(key text PRIMARY KEY REFERENCES job, answer text NOT NULL, saved_by text);
CREATE TABLE save_log(key text, inserted bool);
CREATE TABLE quota(day int PRIMARY KEY, used int NOT NULL DEFAULT 0);
CREATE TABLE clock(day int NOT NULL); INSERT INTO clock VALUES(1); INSERT INTO quota VALUES(1,0);
CREATE TABLE alert(at timestamptz DEFAULT now(), key text, msg text);
"""
key = lambda item, value: hashlib.sha256(f'{item}\0{value}'.encode()).hexdigest()[:32]
def values(n=N): return [(f'spec{i % 400}', f'{i} mm') for i in range(n)]
def enqueue(c, vals):
    """같은 입력이면 다시 넣지 않는다. 새로 들어간 수를 돌려준다."""
    with c.cursor() as cur:
        cur.execute('CREATE TEMP TABLE IF NOT EXISTS inq(key text, item text, value text) ON COMMIT DELETE ROWS')
        with cur.copy('COPY inq FROM STDIN') as cp:
            for i, v in vals: cp.write_row((key(i, v), i, v))
        cur.execute('INSERT INTO job(key,item,value) SELECT DISTINCT ON (key) key,item,value FROM inq ON CONFLICT DO NOTHING'); n = cur.rowcount
    c.commit(); return n
# ---- 가짜 LLM: 기록한 시간만큼 기다리고 정한 비율로 실패한다. 받은 요청을 모두 센다. ----
def fake_llm(secs, fail, poison):
    rng = random.Random(58); lock = threading.Lock(); seen = collections.Counter(); st = collections.Counter()
    class S(BaseHTTPRequestHandler):
        protocol_version = 'HTTP/1.1'
        def log_message(self, *a): pass
        def do_POST(self):
            ks = json.loads(self.rfile.read(int(self.headers['Content-Length'])))
            with lock:
                st['calls'] += 1; dt = rng.choice(secs)/SPEED; bad = rng.random() < fail or any(k['value'] in poison for k in ks)
            time.sleep(dt)
            with lock:
                if bad: st['failed'] += 1
                else:
                    for k in ks: seen[k['key']] += 1
            body = json.dumps({} if bad else {k['key']: k['value'].split()[0] for k in ks}).encode()
            try: self.send_response(500 if bad else 200); self.send_header('Content-Length', str(len(body))); self.end_headers(); self.wfile.write(body)
            except OSError: pass      # 부른 작업자가 이미 죽음
    class Srv(ThreadingHTTPServer):
        daemon_threads = True; request_queue_size = 128
        def handle_error(self, *a): pass      # 강제 종료된 작업자의 끊긴 연결
    s = Srv(('127.0.0.1', 0), S); threading.Thread(target=s.serve_forever, daemon=True).start(); return s, st, seen
def worker(schema, port, limit, wid, naive=False):
    """naive: 검사 코드가 제대로 잡는지 보려고 일부러 허술하게 만든 것(부르기 전에 완료로 적는다)"""
    c = psycopg.connect(DSN, options=f'-c search_path={schema}'); rng = random.Random(wid)
    while True:
        with c.cursor() as cur:
            # 1) 가져오기. 기다리는 일과 임대가 끝난 일을 함께 본다. 실패했던 일은 하나씩 보내 나쁜 값이 다른 값을 막지 않게 한다.
            cur.execute("""WITH a AS (SELECT key,tries FROM job WHERE (state='todo' AND next_at<=now()) OR (state='run' AND lease<now()) ORDER BY (tries>0),next_at,key LIMIT %s FOR UPDATE SKIP LOCKED),
              b AS (SELECT key FROM a WHERE tries=0 UNION ALL (SELECT key FROM a WHERE tries>0 AND NOT EXISTS(SELECT 1 FROM a WHERE tries=0) LIMIT 1))
              UPDATE job j SET state='run',owner=%s,lease=now()+make_interval(secs=>%s),tries=j.tries+1 FROM b WHERE j.key=b.key RETURNING j.key,j.value,j.tries""", (BATCH, str(wid), LEASE))
            js = cur.fetchall(); c.commit()
            if not js:
                cur.execute("SELECT count(*) FROM job WHERE state IN('todo','run')"); left = cur.fetchone()[0]; c.commit()
                if not left: return
                time.sleep(.02); continue
            if naive: cur.execute("UPDATE job SET state='done' WHERE key=ANY(%s)", ([j[0] for j in js],)); c.commit()
            # 2) 한도 1회를 먼저 쓴다. 못 쓰면 일을 돌려놓고 날이 바뀌기를 기다린다.
            cur.execute('UPDATE quota q SET used=used+1 FROM clock WHERE q.day=clock.day AND used<%s RETURNING q.day', (limit,))
            if not cur.fetchone():
                c.rollback(); cur.execute("UPDATE job SET state='todo',tries=tries-1,lease=NULL WHERE key=ANY(%s) AND owner=%s AND state='run'", ([j[0] for j in js], str(wid))); c.commit()
                time.sleep(.05); continue
            c.commit()
            # 3) 부르기
            try:
                q = urllib.request.Request(f'http://127.0.0.1:{port}', json.dumps([dict(key=k, value=v) for k, v, _ in js]).encode(), method='POST')
                ans = json.loads(urllib.request.urlopen(q, timeout=10).read()); err = None
            except (urllib.error.URLError, OSError) as e: ans, err = {}, str(e)[:80]
            # 4) 저장과 완료를 한 번에
            for k, _, tries in js:
                if err is None:
                    cur.execute('INSERT INTO result VALUES(%s,%s,%s) ON CONFLICT DO NOTHING', (k, ans[k], str(wid))); cur.execute('INSERT INTO save_log VALUES(%s,%s)', (k, cur.rowcount == 1))
                    cur.execute("UPDATE job SET state='done',lease=NULL,err=NULL WHERE key=%s", (k,))
                elif tries >= MAXTRY:
                    cur.execute("UPDATE job SET state='dead',lease=NULL,err=%s WHERE key=%s AND owner=%s AND state='run'", (err, k, str(wid)))
                    if cur.rowcount: cur.execute('INSERT INTO alert(key,msg) VALUES(%s,%s)', (k, f'{tries}번 실패: {err}'))
                else:
                    cur.execute("UPDATE job SET state='todo',lease=NULL,err=%s,next_at=now()+make_interval(secs=>%s) WHERE key=%s AND owner=%s AND state='run'", (err, .05*2**tries*(.5+rng.random()), k, str(wid)))
            c.commit()
def scenario(name, fail=0., limit=10**9, workers=8, kills=0, twice=False, poison=(), naive=False):
    # 기록한 응답 시간: 본 실행 D의 호출별 시간
    secs = [json.loads(l)['sec'] for r in (1, 2, 3) for l in open(H/f'runs/D{r}.jsonl', encoding='utf-8') if json.loads(l).get('sec')]
    s = 't_'+name; c = psycopg.connect(DSN, autocommit=False); c.execute(DDL.format(s=s)); c.commit()
    vals = values(); first = enqueue(c, vals); again = enqueue(c, vals) if twice else None
    srv, st, seen = fake_llm(secs, fail, set(poison)); port = srv.server_address[1]; t = time.time(); rng = random.Random(58)
    start = lambda i: (p := mp.Process(target=worker, args=(s, port, limit, i, naive), daemon=True), p.start())[0]
    ps = {i: start(i) for i in range(workers)}; nid = workers; killed = 0; again_mid = None; last = time.time()
    while any(p.is_alive() for p in ps.values()):
        time.sleep(.1)
        used, day, done, left = c.execute("SELECT (SELECT used FROM quota q JOIN clock USING(day)),(SELECT day FROM clock),(SELECT count(*) FROM job WHERE state='done'),(SELECT count(*) FROM job WHERE state IN('todo','run'))").fetchone(); c.commit()
        if used >= limit and left:
            c.execute('INSERT INTO quota SELECT day+1,0 FROM clock'); c.execute('UPDATE clock SET day=day+1'); c.commit()
        if killed < kills and done > (killed+1)*N/(kills+2) and time.time()-last > .1:
            i = rng.choice([i for i, p in ps.items() if p.is_alive()]); ps.pop(i).kill(); ps[nid] = start(nid); nid += 1; killed += 1; last = time.time()
        if twice and again_mid is None and done > N/2: again_mid = enqueue(c, vals)
        if time.time()-t > 100: [p.kill() for p in ps.values()]; print('시간 초과'); break
    sec = time.time()-t; one = lambda q: c.execute(q).fetchone()[0]
    want = {key(i, v): v.split()[0] for i, v in vals}; got = dict(c.execute('SELECT key,answer FROM result').fetchall()); dead = {r[0] for r in c.execute("SELECT key FROM job WHERE state='dead'")}
    quota = c.execute('SELECT day,used FROM quota ORDER BY day').fetchall()
    r = dict(name=name, fail=fail, limit=limit if limit < 10**9 else None, workers=workers, killed=killed, jobs=one('SELECT count(*) FROM job'), first_insert=first, second_insert=again, second_insert_mid=again_mid,
        saved=len(got), dead=len(dead), alerts=one('SELECT count(*) FROM alert'), missing=len(set(want)-set(got)-dead), wrong=sum(got[k] != want[k] for k in got),
        dup_saved=one('SELECT count(*) FROM (SELECT key FROM save_log WHERE inserted GROUP BY key HAVING count(*)>1) x')+one('SELECT count(*)-count(DISTINCT key) FROM result'),
        dup_blocked=one('SELECT count(*) FROM save_log WHERE NOT inserted'), answered_twice=sum(x-1 for x in seen.values() if x > 1), calls=st['calls'], calls_failed=st['failed'],
        quota_used=sum(u for _, u in quota), days=len(quota), max_day=max(u for _, u in quota), over_limit=sum(max(0, u-limit) for _, u in quota)+max(0, st['calls']-sum(u for _, u in quota)), sec=round(sec, 1), dead_expected=len(poison))
    r['pass'] = r['missing'] == r['dup_saved'] == r['over_limit'] == r['wrong'] == 0 and r['jobs'] == N and r['dead'] == r['alerts']
    srv.shutdown(); o = H/'results/ops'; o.mkdir(parents=True, exist_ok=True); json.dump(r, open(o/f'{name}.json', 'w', encoding='utf-8', newline='\n'), ensure_ascii=False, indent=1); print(json.dumps(r, ensure_ascii=False))
POISON = tuple(f'{i} mm' for i in range(0, N, 1000))
T = dict(fail0=dict(), fail5=dict(fail=.05), fail20=dict(fail=.2), kill=dict(fail=.05, kills=10), twice=dict(twice=True), limit=dict(limit=100), poison=dict(poison=POISON), naive=dict(kills=10, naive=True), all=dict(fail=.05, limit=100, kills=10, twice=True, poison=POISON))
if __name__ == '__main__':
    a = sys.argv[1]
    if a == 'up': up()
    elif a == 'down': print(docker('rm', '-f', '-v', NAME).stdout.strip())
    else: scenario(sys.argv[2], **T[sys.argv[2]])
