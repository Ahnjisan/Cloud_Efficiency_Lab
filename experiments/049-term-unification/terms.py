"""Experiment 049 synthetic data: concepts, web expressions, vendor product phrases, internal terms, order-history bridges.

Everything here is hand-written or generated from SEED. No real company names, no real factory-registry rows.
Standard library only, so calculate.py and the tests can import it without the embedding environment.
"""
import random
import unicodedata

SEED = 49
VENDORS = 5000
# (id, type, base expressions). Types pick the mechanical suffix variants below.
CONCEPTS = [
    ("cnc_machining", "process", ["CNC 가공", "씨엔씨 가공", "MCT 가공", "머시닝", "머시닝센터 가공", "절삭가공", "machining", "CNC machining", "CNC 밀링", "밀링가공", "정밀 절삭가공", "기계가공"]),
    ("cnc_machine_sales", "service", ["CNC 기계 판매", "CNC 장비 판매", "머시닝센터 판매", "공작기계 판매", "중고 CNC 매매", "CNC 선반 판매", "공작기계 유통", "machine tool sales"]),
    ("turning", "process", ["선반 가공", "CNC 선반가공", "터닝", "turning", "자동선반 가공", "복합선반 가공", "선삭"]),
    ("mold_making", "service", ["금형 제작", "금형 설계·제작", "사출금형 제작", "프레스금형 제작", "mold making", "금형 제조", "몰드 제작", "금형 신작"]),
    ("mold_repair", "service", ["금형 수리", "금형 보수", "금형 수정", "금형 유지보수", "mold repair", "금형 용접 보수", "금형 정비", "금형 A/S"]),
    ("plating", "process", ["도금", "전기도금", "아연도금", "니켈도금", "크롬 도금", "plating", "무전해 도금", "표면처리(도금)"]),
    ("painting", "process", ["도장", "분체도장", "액체도장", "페인팅", "painting", "전착도장", "분체 코팅 도장", "도색"]),
    ("heat_treatment", "process", ["열처리", "고주파 열처리", "침탄 열처리", "진공열처리", "heat treatment", "담금질", "소입", "QT 처리"]),
    ("sheet_metal", "process", ["판금", "판금 가공", "정밀판금", "sheet metal", "절곡", "NCT 가공", "박판 가공", "벤딩"]),
    ("injection_molding", "process", ["사출", "사출 성형", "플라스틱 사출", "injection molding", "사출물", "인젝션", "수지 성형"]),
    ("welding", "process", ["용접", "TIG 용접", "아르곤 용접", "로봇용접", "welding", "CO2 용접", "제관 용접", "알곤용접"]),
    ("press", "process", ["프레스 가공", "프레스", "스탬핑", "stamping", "프레스 성형", "순차이송 프레스", "타발"]),
    ("casting", "process", ["주조", "다이캐스팅", "die casting", "주물", "정밀주조", "사형주조", "캐스팅"]),
    ("forging", "process", ["단조", "열간단조", "냉간단조", "forging", "형단조", "자유단조"]),
    ("laser_cutting", "process", ["레이저 절단", "레이저 커팅", "laser cutting", "레이저가공", "파이버 레이저 절단", "레이져 컷팅"]),
    ("edm", "process", ["와이어 컷", "와이어컷팅", "방전가공", "EDM", "wire cut", "와이어 방전", "형조방전"]),
    ("grinding", "process", ["연마", "연삭", "평면연삭", "grinding", "원통연삭", "센터리스 연마", "그라인딩"]),
    ("anodizing", "process", ["아노다이징", "양극산화", "anodizing", "알마이트", "경질 아노다이징", "양극산화 피막처리"]),
    ("tolerance_fine", "spec", ["정밀가공 공차 0.01mm", "공차 0.01mm 가공", "±0.01mm 정밀가공", "공차 ±0.01 가공품", "허용공차 0.01mm 절삭", "0.01mm급 정밀 가공"]),
    ("tolerance_coarse", "spec", ["일반가공 공차 0.1mm", "공차 0.1mm 가공", "±0.1mm 일반가공", "공차 ±0.1 가공품", "허용공차 0.1mm 절삭", "0.1mm급 일반 가공"]),
    ("aluminum", "material", ["알루미늄", "알미늄", "aluminum", "AL6061", "A6061", "알루미늄 합금", "AL 소재", "두랄루민"]),
    ("aluminum_sales", "service", ["알루미늄 판매", "알루미늄 판재 판매", "알루미늄 도매", "알루미늄 자재상", "AL 소재 판매", "비철금속 유통(알루미늄)", "알루미늄 봉재 유통"]),
    ("stainless", "material", ["스테인리스", "스텐", "SUS", "SUS304", "스테인레스", "stainless steel", "STS304", "스텐레스강"]),
    ("carbon_steel", "material", ["탄소강", "S45C", "SM45C", "carbon steel", "기계구조용 탄소강", "SS400", "일반 구조용 강재"]),
    ("brass", "material", ["황동", "신주", "brass", "동합금", "C3604", "놋쇠"]),
    ("titanium", "material", ["티타늄", "titanium", "타이타늄", "Ti-6Al-4V", "티탄", "티타늄 합금"]),
    ("engineering_plastic", "material", ["엔지니어링 플라스틱", "엔프라", "MC나일론", "POM", "PEEK", "아세탈", "engineering plastic"]),
    ("rubber", "material", ["고무", "실리콘 고무", "NBR", "rubber", "합성고무", "우레탄 고무"]),
    ("bracket", "item", ["브래킷", "브라켓", "bracket", "브라케트", "고정 브래킷", "BRKT", "마운트 브래킷"]),
    ("housing", "item", ["하우징", "housing", "케이싱", "하우징 케이스", "하우징(케이스)", "외함"]),
    ("shaft", "item", ["샤프트", "shaft", "샤후트", "회전축", "스핀들 샤프트", "구동축"]),
    ("gear", "item", ["기어", "치차", "gear", "톱니바퀴", "스퍼기어", "헬리컬 기어", "감속기어"]),
    ("bearing", "item", ["베어링", "bearing", "볼베어링", "구름베어링", "베아링", "롤러 베어링"]),
    ("fastener", "item", ["볼트", "너트", "체결부품", "fastener", "볼트·너트", "스크류", "나사"]),
    ("spring", "item", ["스프링", "용수철", "spring", "압축 스프링", "코일 스프링", "판스프링"]),
    ("hydraulic_cylinder", "item", ["유압 실린더", "hydraulic cylinder", "유압 램", "실린더(유압)", "유압 잭 실린더", "유압실린더 ASSY"]),
    ("motor", "item", ["전동기", "모터", "motor", "서보모터", "인덕션 모터", "AC 모터", "유도전동기"]),
    ("motor_repair", "service", ["모터 수리", "전동기 수리", "모터 권선 수리", "모터 재권선", "motor repair", "전동기 정비", "모터 오버홀"]),
    ("jig", "item", ["지그", "치공구", "jig", "고정구", "검사 지그", "픽스처", "JIG & FIXTURE"]),
    ("gasket", "item", ["가스켓", "개스킷", "gasket", "패킹", "씰 가스켓", "가스켓 패킹"]),
    ("conveyor", "item", ["컨베이어", "콘베어", "conveyor", "컨베어", "벨트 컨베이어", "롤러 컨베이어"]),
]
SUFFIX = {"process": ["", "", "품", " 제품", " 임가공"], "material": ["", "", " 제품", " 가공품", " 부품"], "item": ["", "", "류", " 부품", " 외"],
          "service": ["", "", "업", " 전문"], "spec": ["", ""]}
TRAP_PAIRS = [("mold_making", "mold_repair"), ("cnc_machining", "cnc_machine_sales"), ("plating", "painting"), ("aluminum", "aluminum_sales"),
              ("tolerance_fine", "tolerance_coarse")]
EXTRA_TRAP_PAIRS = [("motor", "motor_repair")]
OOV = ["김치", "절임식품", "두부", "과자", "빵류", "생수", "건강기능식품", "사료", "비료", "농약", "화장품", "화장품 용기", "샴푸", "세제", "의류", "작업복",
       "양말", "원단", "직물", "가방", "신발", "가구", "사무용 가구", "침대 매트리스", "싱크대", "창호", "유리", "거울", "타일", "벽지", "페인트",
       "레미콘", "아스콘", "시멘트 블록", "골판지 상자", "포장지", "인쇄물", "라벨 스티커", "명함", "간판", "현수막", "문구류", "완구", "악기",
       "안경테", "콘택트렌즈", "의약품", "주사기", "마스크", "물티슈", "기저귀", "도시락", "커피 원두", "차류", "수산물 가공품", "육가공품",
       "떡", "면류", "소스", "아이스크림"]

# Internal terms: concept -> [(customer, term, kind)]. kinds: exact / variant / synonym / code_hint / code.
INTERNAL = {
    "cnc_machining": [("A", "MCT 가공품", "exact"), ("B", "가공-02 절삭", "code_hint"), ("A", "절삭 외주", "synonym")],
    "cnc_machine_sales": [("A", "공작기계 판매", "exact"), ("B", "설비구매-CNC", "code_hint"), ("B", "머시닝센터 구입처", "synonym")],
    "turning": [("A", "선반 물", "synonym"), ("B", "가공-01 선삭", "code_hint"), ("A", "T-가공", "code")],
    "mold_making": [("A", "금형 신규", "synonym"), ("B", "금형-N", "code_hint"), ("B", "금형-제작", "variant")],
    "mold_repair": [("A", "금형 AS", "variant"), ("B", "금형-R", "code_hint"), ("A", "형 수리", "synonym")],
    "plating": [("A", "도금", "exact"), ("B", "표면-01 도금", "code_hint"), ("B", "PL 처리", "code")],
    "painting": [("A", "분체 도장", "variant"), ("B", "표면-02 도장", "code_hint"), ("A", "칠 작업", "synonym")],
    "heat_treatment": [("A", "열처리", "exact"), ("B", "HT 외주", "code_hint"), ("A", "경화 처리", "synonym")],
    "sheet_metal": [("A", "판금물", "synonym"), ("B", "SM-가공", "code"), ("B", "판금-가공", "variant")],
    "injection_molding": [("A", "사출품", "exact"), ("B", "성형-01 사출", "code_hint"), ("A", "플라스틱 성형물", "synonym")],
    "welding": [("A", "용접물", "synonym"), ("B", "W-외주", "code"), ("B", "tig 용접", "variant")],
    "press": [("A", "프레스물", "synonym"), ("B", "성형-02 프레스", "code_hint"), ("A", "P-가공", "code")],
    "casting": [("A", "주물품", "exact"), ("B", "소재-C 주조", "code_hint"), ("B", "다이 캐스팅", "variant")],
    "forging": [("A", "단조품", "exact"), ("B", "소재-F", "code"), ("A", "단조 소재", "synonym")],
    "laser_cutting": [("A", "레이저 컷", "synonym"), ("B", "절단-L", "code_hint"), ("B", "레이저-절단", "variant")],
    "edm": [("A", "와이어 가공", "synonym"), ("B", "W/C", "code"), ("A", "방전 가공", "variant")],
    "grinding": [("A", "연마 외주", "synonym"), ("B", "G-가공", "code"), ("B", "연삭", "exact")],
    "anodizing": [("A", "아노다이징", "exact"), ("B", "표면-03 피막", "code_hint"), ("A", "알루마이트", "synonym")],
    "tolerance_fine": [("A", "정밀급(±0.01)", "synonym"), ("B", "등급-P 0.01", "code_hint"), ("A", "공차 0.01 mm 가공", "variant")],
    "tolerance_coarse": [("A", "일반급(±0.1)", "synonym"), ("B", "등급-G 0.1", "code_hint"), ("B", "공차 0.1 mm 가공", "variant")],
    "aluminum": [("A", "AL재", "synonym"), ("B", "소재-AL", "code_hint"), ("A", "알루미늄", "exact")],
    "aluminum_sales": [("A", "AL 원자재 구매처", "synonym"), ("B", "자재상-AL", "code_hint"), ("B", "알루미늄-판매", "variant")],
    "stainless": [("A", "SUS재", "synonym"), ("B", "소재-ST", "code"), ("A", "S.U.S", "variant")],
    "carbon_steel": [("A", "45C", "synonym"), ("B", "소재-CS", "code"), ("B", "S45C", "exact")],
    "brass": [("A", "황동재", "synonym"), ("B", "소재-BS", "code"), ("A", "신주", "exact")],
    "titanium": [("A", "Ti재", "synonym"), ("B", "소재-TI", "code_hint"), ("B", "티타늄", "exact")],
    "engineering_plastic": [("A", "엔플라", "synonym"), ("B", "소재-EP", "code"), ("A", "MC 나일론", "variant")],
    "rubber": [("A", "고무물", "synonym"), ("B", "소재-RB", "code"), ("B", "실리콘-고무", "variant")],
    "bracket": [("A", "브라켓트", "synonym"), ("B", "BK-부품", "code"), ("A", "브래킷", "exact")],
    "housing": [("A", "하우징", "exact"), ("B", "HSG", "code"), ("B", "케이스 본체", "synonym")],
    "shaft": [("A", "축 가공품", "synonym"), ("B", "SFT", "code"), ("A", "샤프트", "exact")],
    "gear": [("A", "기어류", "exact"), ("B", "GR-부품", "code"), ("B", "치차 류", "variant")],
    "bearing": [("A", "베어링", "exact"), ("B", "BRG", "code"), ("A", "볼 베어링", "variant")],
    "fastener": [("A", "체결류", "synonym"), ("B", "FS-부품", "code"), ("B", "볼트/너트", "variant")],
    "spring": [("A", "스프링", "exact"), ("B", "SPG", "code"), ("A", "탄성 부품", "synonym")],
    "hydraulic_cylinder": [("A", "유압-실린더", "variant"), ("B", "유압-CYL", "code_hint"), ("A", "유압 작동기", "synonym")],
    "motor": [("A", "모터", "exact"), ("B", "MTR", "code"), ("B", "구동 모터", "synonym")],
    "motor_repair": [("A", "모터 수리", "exact"), ("B", "수리-MTR", "code_hint"), ("A", "모터 되감기", "synonym")],
    "jig": [("A", "치구", "synonym"), ("B", "JG-제작", "code"), ("B", "검사-지그", "variant")],
    "gasket": [("A", "가스켓", "exact"), ("B", "GSK", "code"), ("A", "밀봉 패킹", "synonym")],
    "conveyor": [("A", "컨베이어", "exact"), ("B", "CV 설비", "code_hint"), ("B", "이송 라인", "synonym")],
}
KINDS = ("exact", "variant", "synonym", "code_hint", "code")
BRIDGE_ORDERS, BRIDGE_NOISE, BRIDGE_SHARES = 3, 0.10, (0.3, 0.7)


def normalize(text):
    """Rule normalisation key (stage 2): NFKC, lower case, drop a trailing 등/외, remove spaces and ()[]·-_/. characters."""
    t = unicodedata.normalize("NFKC", text).lower().strip()
    for tail in (" 등", " 외"):
        if t.endswith(tail):
            t = t[:-len(tail)].strip()
    return "".join(ch for ch in t if not ch.isspace() and ch not in "()[]·-_/.")


def split_phrase(phrase):
    """Product phrase -> raw pieces (comma separated, empty pieces dropped)."""
    return [p.strip() for p in phrase.split(",") if p.strip()]


def variants(concept_type, base):
    out = []
    for b in base:
        for s in SUFFIX[concept_type]:
            out.append(b + s)
            if " " in b:
                out.append(b.replace(" ", "") + s)
    return list(dict.fromkeys(out))


def build(seed=SEED, vendors=VENDORS):
    """Returns (expr: raw expression -> concept or 'oov:<term>', vendor rows [{id, phrase, concepts}])."""
    rng = random.Random(seed)
    expr = {}
    pools = {}
    for cid, ctype, base in CONCEPTS:
        v = variants(ctype, base)
        pools[cid] = (v, [1 / (i + 1) for i in range(len(v))])
        for e in v:
            expr[e] = cid
    for o in OOV:
        expr[o] = "oov:" + o
    order = [c[0] for c in CONCEPTS]
    rng.shuffle(order)
    weight = [1 / (i + 1) ** 0.8 for i in range(len(order))]
    rows = []
    for i in range(vendors):
        k = rng.choices((1, 2, 3), (50, 35, 15))[0]
        cs = list(dict.fromkeys(rng.choices(order, weight, k=k)))
        pieces = []
        for c in cs:
            pieces += rng.choices(pools[c][0], pools[c][1], k=rng.choice((1, 1, 2)))
        if rng.random() < 0.35:
            pieces.append(rng.choice(OOV))
        if rng.random() < 0.10:
            pieces.append(rng.choice(pieces))                       # the same word repeated
        if rng.random() < 0.20:
            j = rng.randrange(len(pieces))
            pieces[j] = pieces[j].upper() if rng.random() < 0.5 else pieces[j].lower()
        sep = rng.choice((", ", ",", ", "))
        phrase = sep.join(pieces)
        if rng.random() < 0.15:
            phrase += " 등"
        if rng.random() < 0.10:
            phrase += ",  ,  ,"                                     # empty slots as in the registry
        rows.append({"id": i, "phrase": phrase, "concepts": cs})
    return expr, rows


def truth_by_key(expr):
    """Normalised key -> concept, for looking up the truth of a raw piece (case changes and a trailing 등 keep the concept)."""
    return {normalize(e): c for e, c in expr.items()}


def internal_terms():
    return [{"concept": c, "customer": cust, "term": term, "kind": kind} for c, rows in INTERNAL.items() for cust, term, kind in rows]


def bridges(rows, seed=SEED):
    """Order-history bridges: for every internal term, 3 vendor ids (10% noise) and its position in the bridge order (first 30% / 70% get a bridge)."""
    rng = random.Random(seed + 1)
    terms = internal_terms()
    by_concept = {}
    for r in rows:
        for c in r["concepts"]:
            by_concept.setdefault(c, []).append(r["id"])
    rank = list(range(len(terms)))
    rng.shuffle(rank)
    out = []
    for i, t in enumerate(terms):
        ids = [rng.randrange(len(rows)) if rng.random() < BRIDGE_NOISE else rng.choice(by_concept[t["concept"]]) for _ in range(BRIDGE_ORDERS)]
        out.append({"vendors": ids, "order": rank.index(i) / len(terms)})
    return out
