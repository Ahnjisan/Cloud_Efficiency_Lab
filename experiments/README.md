# Experiments

학습 중 직접 확인할 필요가 생긴 내용을 검증하는 공간입니다. 작은 입력을 이용한 비용 계산 검증, 공개·저장 자료를 이용한 분석 방법 비교, 기존 논문·도구·모델의 전체 또는 축소 재현을 할 수 있습니다. AWS 실험은 필요한 경우에만 제한된 범위로 수행합니다.

## 분류 기준

실험은 AWS 서비스별이 아니라 연구 질문별로 독립적인 폴더에 묶습니다. 향후 폴더명은 `001-ec2-rightsizing`, `002-cost-anomaly-detection`처럼 정할 수 있습니다. 이는 이름의 예시이며 실제 실험 폴더가 아닙니다.

[커리큘럼](../studies/curriculum.md)의 어느 과정에서든 검증이 필요한 질문이 생기면 독립적인 실험으로 관리합니다. 자체 질문에 대한 실험과 기존 논문·모델의 재현을 구분합니다.

## 실험 기록 원칙

[실험 안내](experiment-guide.md)에서 실행 전 설계, 비용 비교와 재현 기록 기준을 확인할 수 있습니다.

각 실험의 README에서 필요한 범위에 따라 다음을 찾을 수 있도록 기록합니다.

- 질문과 가설 또는 확인 목표
- 데이터 출처와 실제·합성 여부
- 실행 환경과 의존성
- 비교 기준선과 변경 조건
- 측정 지표와 실행 방법
- 원본 결과와 집계 방법
- 결과 해석, 한계, 재현 범위

AWS·Docker·Kubernetes 실험은 사용한 환경·버전, 자원 구성·제한, 부하와 측정 조건을 기록합니다. 비용·성능 비교에서는 동일한 업무량과 품질 요구를 기준으로 삼고, 조건 차이가 있으면 함께 명시합니다. 자료가 부족하면 판단을 보류합니다.

모델 실험에는 필요한 경우 학습·튜닝·평가 자료의 구분과 난수 시드를 남깁니다. 기존 연구와 조건이 다르면 전체 재현이라고 부르지 않고 축소 재현 또는 방법을 참고한 별도 실험으로 구분합니다.

작은 실험은 README 하나와 최소한의 실행 파일만 사용해도 됩니다. `data/`, `scripts/`, `results/` 등의 하위 폴더는 실제 자료가 생길 때만 만듭니다.

AWS 자원 생성·실행은 필수가 아닙니다. AWS 등 유료 자원을 쓰는 실험은 실행 전에 대상, 예상 비용과 가정, 위험, 유지 시간, 중단 조건, 정리 방법을 검토하고 사용자 승인을 받은 범위에서만 수행합니다. 미측정, 실패, 효과가 없었던 결과도 그대로 기록합니다.

## 실험 목록

- [001 · EBS 낭비 탐지 규칙 로컬 검증](001-ebs-waste-rules/README.md) — 가상 볼륨 8건과 충돌 우선순위 2건 재현
- [002 · EBS 규칙 신규 반례 평가](002-ebs-rule-robustness/README.md) — 합성 11건과 보류의 영향
- [003 · EC2·EBS 비용 시뮬레이션](003-aws-cost-simulation/README.md) — 가상 비용 8가지 조건
- [004 · Terraform 변경 근거](004-terraform-evidence/README.md) — 합성 Plan 추출과 민감정보 처리
- [005 · Docker 워크로드 자원 효율 실측](005-container-resource-efficiency/README.md) — CPU 한도별 두 차례 반복
- [006 · Kubernetes 자원 검증](006-kubernetes-resource-efficiency/README.md) — 정적 비용 모형과 실제 Requests 배치·Limits 부하
- [007 · InfraFit 통합 가능성](007-infrafit-feasibility/README.md) — 품질·결측·중복 비용을 포함한 합성 판정
- [008 · 청구·변경·피크 관측 대사](008-evidence-reconciliation/README.md) — 지연 도착, 중복, 불일치와 재대사
- [009 · EBS 기록 최신성과 보류 검토 비용](009-ebs-review-cost/README.md) — 최신성 기준에 따른 오탐과 검토량
- [010 · CPU 한도별 품질 기준 재검증](010-cpu-quality-envelope/README.md) — 보존 로그 분석과 전용 환경 반복 절차
- [011 · 약정·피크 겹침·전환비 민감도](011-cost-quality-sensitivity/README.md) — 비용과 품질에 따른 채택 조건
- [012 · 실제 Terraform Plan JSON 호환성](012-terraform-plan-compatibility/README.md) — 내장 리소스의 모듈 주소·교체·민감도·미확정 값
- [013 · 피크 품질 악화 후 CPU 한도 롤백](013-peak-rollback/README.md) — 전용 로컬 컨테이너의 기준·축소·복원 실측
- [014 · AWS provider의 실제 EC2·EBS Plan](014-aws-provider-plan/README.md) — AWS API를 호출하지 않는 생성 계획과 필드 호환성
- [015 · Kubernetes 반복 부하와 Deployment 롤백](015-kubernetes-rollback/README.md) — 전용 Minikube에서 CPU 축소·복원 반복

### IoT 파이프라인·생성형 AI·모델 학습 (로컬·합성·계산, AWS 호출 없음)

서울 리전 요율은 [Price List 사본](../references/aws-price-list-apn2-2026-11-13.json)에서 읽는다. 실제 프로젝트의 비용 구조를 미리 확인하기 위한 묶음이며, 실제 계정 데이터로 다시 확인할 점은 [InfraFit 적용 메모](infrafit-pipeline-ai-rules.md)에 정리했다.

- [016 · IoT Core 메시지 묶음](016-iot-message-batching/README.md) — 5 KB 계량 단위와 묶음 크기·지연의 교환
- [017 · Firehose 버퍼와 작은 파일](017-firehose-buffer-small-files/README.md) — 버퍼 설정별 S3 객체 수·신선도 시뮬레이션
- [018 · 저장 형식·파티션별 스캔량](018-format-partition-scan/README.md) — CSV·Parquet·파티션의 읽은 바이트 대리 측정
- [019 · 파이프라인 단위 비용](019-pipeline-unit-cost/README.md) — 센서 1,000건당 비용과 데이터 신선도
- [020 · Bedrock 토큰·캐싱](020-bedrock-token-caching/README.md) — 에이전트 호출 증폭과 캐싱 손익분기
- [021 · 일별 비용 급증 탐지](021-daily-cost-spike-detection/README.md) — 단순 규칙 3개의 오탐·미탐·지연
- [022 · GPU 학습 유휴 비용 (선택)](022-gpu-training-idle-cost/README.md) — 상시 실행·스케줄·학습 작업 분리와 잔존 비용
- [023 · 실제 계정의 일별 비용으로 R-COST-1 점검](023-real-cost-spike-check/README.md) — 실제 청구 410일에서 월 경계·세금 오탐 확인, 기준값은 보류
- [024 · 비용 급증 규칙 보완과 작은 급증 재평가](024-cost-spike-rule-fixes/README.md) — 세금 분리·최소 증가액·달력 보정으로 실제 오탐 27→0건, 작은 급증 재현율 21.5%

#### 016~022 테스트 기록 (2026-11-13, Windows 11, Python 3.14.7, pyarrow 26.0.1)

| 실험 | 단위 테스트 | `result.json` 재현 |
|---|---|---|
| 016 | 8개 통과 | 테스트 안에서 재실행·일치 |
| 017 | 6개 통과 | 테스트 안에서 재실행·일치 |
| 018 | 8개 통과(소형 데이터) | **전체 재실행 미실시**(약 31분). 소형 데이터로 결정성만 테스트 |
| 019 | 4개 통과 | 테스트 안에서 재실행·일치 |
| 020 | 8개 통과 | 테스트 밖에서 전체 재실행(약 1.5분), 저장 결과와 일치 |
| 021 | 7개 통과 | 테스트 안에서 재실행·일치 |
| 022 | 5개 통과 | 테스트 안에서 재실행·일치 |
| 023 | 5개 통과(합성 데이터) | 실제 원본은 저장소 밖. 024 이전 규칙에 고정해 원본으로 재실행, 경보 수·위치 일치(비율 표시만 정밀도 수정) |
| 024 | 3개 통과(합성 데이터) | 합성 부분은 테스트 안에서 재실행·일치. 실제 부분은 원본(저장소 밖)으로 재실행해 일치 |

같은 시점에 기존 [InfraFit 종단 간 테스트](../infrafit/test_cli.py) 11개와 010 테스트 2개도 다시 실행해 통과했다. 001~015의 다른 실험 스크립트와 Docker·Kubernetes 실측은 이번에 다시 실행하지 않았다.

### InfraFit 확장 범위: 누수 패턴·컨테이너·LLM 비용·설계 단계 모델 (026~036, 로컬·합성·계산, AWS 호출 없음)

서울 리전 요율은 [2026-11-15 사본](../references/aws-price-list-apn2-2026-11-15.json)에서만 읽고 금액은 `Decimal`로 계산한다. 두 기준 시나리오와 공통 모듈(요율 읽기·서비스 팩)은 [scenarios](scenarios/README.md)에 있다. 패턴별 정리는 [누수 패턴 방법 노트](../studies/methods/cost-leak-patterns.md), 규칙 후보는 [InfraFit 적용 메모](infrafit-pipeline-ai-rules.md#확장-범위-규칙-후보-026036)에 있다.

- [026 · 과금 단위 올림의 일반식](026-billing-unit-rounding/README.md) — 평균 기반 추정은 단위 경계 바로 아래·분산이 클 때만 크게 틀림(H1 기각), 평균이 단위의 절반 미만이면 낭비율 50% 초과(H2 지지)
- [027 · 같은 데이터의 중복 전송](027-duplicate-transfer/README.md) — 바이트 과금 양이 원본의 189배, 중복 경로 제거로 37% 절감. 금액은 GB 요율이 높은 단계(NAT·로그)가 정함
- [028 · NAT vs VPC 엔드포인트 손익분기](028-nat-vs-vpc-endpoint/README.md) — 2 AZ·엔드포인트 1개 손익분기 월 387 GB, 소규모에서는 S3 게이트웨이 엔드포인트만 이득
- [029 · 상시 고정비와 일정 기반 중지](029-fixed-cost-scheduling/README.md) — 삭제만 가능한 자원 때문에 근무 시간 일정 절감 13%, NextGen 전환 시 63%. RDS 중지 후 잊으면 절감의 33%만 남음
- [030 · 숨은 최소 요금](030-hidden-minimum-charges/README.md) — 시나리오 ②에서 최소치가 정하는 비용 431 USD > 모델 토큰 175 USD, 작은 캐시는 Valkey가 Redis OSS보다 93% 저렴
- [031 · 컨테이너 실행 방식 비교](031-container-runtime-cost/README.md) — "요청 감소 → 비용 감소"는 실행 방식마다 다른 계단 함수(H0 기각). Fargate는 허용 조합 경계에서만, EKS+EC2는 노드 수가 바뀔 때만 줄고 Lambda는 무관
- [032 · LLM 요청 1건당 비용 분해와 호출 증폭](032-llm-request-cost-breakdown/README.md) — 모델 토큰은 챗봇 요청의 27%, 에이전트 호출 4회 = 5.83배, Haiku 4.5의 최소 캐시 4,096토큰 때문에 고정 앞부분 캐시 절감 0%. 모델 배분은 판단 보류
- [033 · 입력 토큰 정의 차이와 교차 확인](033-input-token-definitions/README.md) — Converse(캐시 제외)·Responses(포함)·CloudWatch(미확인). 청구 수량 비교로 캐시 비중 1%까지 정의 판별
- [034 · 측정 비용](034-observability-cost/README.md) — 고차원 지표 92.6배, 디바이스별 지표 90 USD > 같은 데이터 EMF 수집 5.50 USD, 무기한 보관 저장 > 수집은 25개월째
- [035 · 캐시 축출 정책 (로컬 Redis 실측)](035-cache-eviction-policy/README.md) — 같은 10 MB에서 allkeys-lru 0.785 > volatile-lru 0.757 > volatile-ttl 0.720, 원본 호출 23% 차이
- [036 · 설계 단계 아키텍처 비용 모델 원형](036-architecture-cost-model/README.md) — 019 1,000건당 비용 8개 완전 재현, 두 시나리오의 구성 요소별 청구·사용량 기반 금액과 패턴 표시

#### 026~036 테스트 기록 (2026-11-15, Windows 11, Python 3.14.7, Docker 29.8.2)

| 실험 | 단위 테스트 | `result.json` 재현 |
|---|---|---|
| scenarios | 8개 통과 | 해당 없음(공통 모듈) |
| 026 | 5개 통과 | 테스트 안에서 재실행·일치(약 6초) |
| 027 | 4개 통과 | 테스트 안에서 재실행·일치 |
| 028 | 4개 통과 | 테스트 안에서 재실행·일치 |
| 029 | 4개 통과 | 테스트 안에서 재실행·일치 |
| 030 | 4개 통과 | 테스트 안에서 재실행·일치 |
| 031 | 5개 통과 | 테스트 안에서 재실행·일치 |
| 032 | 5개 통과 | 테스트 안에서 재실행·일치 |
| 033 | 5개 통과 | 테스트 안에서 재실행·일치 |
| 034 | 4개 통과 | 테스트 안에서 재실행·일치 |
| 035 | 6개 통과 | Redis 측정은 Docker로 1회 실행(정책별 3회, 시작 시 여유 메모리 3.34 GiB — 기준 4 GiB 미만이지만 사용자 지시로 실행). 테스트는 저장된 측정값에서 요약 재계산(`--resummarize`)·일치. 컨테이너·이미지 삭제 확인 |
| 036 | 5개 통과 | 테스트 안에서 재실행·일치, 019 재현 8개 일치 |

### 측정 기록 구조화 파이프라인·사내 챗봇 (로컬·합성·계산, 040은 실제 AWS 호출)

사람이 올린 측정지(손글씨 사진·CSV)를 S3 → SQS → 구조화 워커 → Textract → Bedrock으로 구조화하고, 챗봇이 PostgreSQL 조회 결과를 Bedrock에 넘기는 구조(EKS, 서울 리전)의 비용을 계산한다. 데이터는 모두 합성이고 작업량·토큰은 가정값이다. 요율은 [2026-11-15 사본](../references/aws-price-list-apn2-2026-11-15.json)과, 사본에 없는 Textract·SQS의 [rates_manual.json](037-measurement-sheet-unit-cost/rates_manual.json)(서울 Price List 오퍼, 2026-11-27 확인)에서 읽는다. Bedrock은 Global 교차 리전 요율이며 국내 처리 요율은 확인 필요다.

- [037 · 측정지 1장당 구조화 비용](037-measurement-sheet-unit-cost/README.md) — 기준 구성 장당 0.0197 USD 중 Textract 69%·Bedrock 30%·S3+SQS 0.26%. Textract 종류가 모델보다 비용을 크게 바꿈(8.8배 대 1.7배)
- [038 · 재시도·중복 처리 비용](038-retry-duplicate-cost/README.md) — 방지 없이 visibility timeout 30초면 OCR 21% 추가. 파일 해시만으로 막으면 재구조화 요청을 100% 잘못 막음, 요청 종류 구분 + OCR 재사용(C)은 오판 0
- [039 · 워커 상시 실행 vs KEDA 0까지 축소](039-worker-scale-to-zero/README.md) — 공유 노드면 절감 0, Fargate면 81~94% 절감하지만 꺼진 상태 도착분은 약 96초 대기. 파드 시작 로컬 실측(캐시 있음 1.1초, 없음 12.8초)
- [040 · Textract + Bedrock vs Bedrock 이미지 직접 입력 (실제 AWS 호출)](040-ocr-vs-multimodal-plan/README.md) — 컴퓨터로 만든 손글씨풍 측정지 30장(손글씨 숫자 805개), Bedrock 540회·약 5.21 USD. Sonnet 4.6 이미지 직접(P2) 98.8%·장당 0.0135 USD로 Textract 경유(P1) 95.7%·0.0245 USD보다 정확하고 쌌다. Textract는 소수점을 쉼표로 읽는 오류가 전달됨, Haiku 이미지 직접은 한글 항목명 오독. 1% 목표는 충족 미확인(합성 손글씨)
- [041 · 챗봇 조회 결과를 LLM에 얼마나 넘기나](041-chatbot-result-size/README.md) — 1,000행 원본 JSON은 사전 집계의 9.7배, JSON은 CSV의 2.4~2.7배 토큰, 1,000행에서는 컨텍스트 한도에 닿지 않음

#### 037~041 테스트 기록 (2026-11-27, Windows 11, Python 3.14.7, Docker 29.8.2, Minikube v1.39.0; 040은 AWS CloudShell·CLI 2.41.0)

| 실험 | 단위 테스트 | `result.json` 재현 |
|---|---|---|
| 037 | 5개 통과 | 테스트 안에서 재실행·일치 |
| 038 | 6개 통과 | 테스트 안에서 재실행·일치(시드 3개 × 5,000장, 약 2.5초) |
| 039 | 8개 통과 | 계산은 테스트 안에서 재실행·일치. 파드 시작 실측(`measure.py`)은 1회 실행(10회 측정), 테스트는 저장된 `measurement.json`의 기록·정리 확인만 검사 |
| 040 | 10개 통과 | 채점은 저장소 밖 원본(응답 540개)에서 재실행·일치(원본이 있을 때만 테스트). 실제 AWS 호출: Textract 30회, Bedrock 540회(Haiku 4.5·Sonnet 4.6), CloudShell, 예상 비용 5.21 USD, 정리 확인 |
| 041 | 7개 통과 | 테스트 안에서 재실행·일치 |

### 수리·구매 판단 에이전트의 설계 단계 비용 (로컬·합성·계산)

자연어 구매요청을 받아 수리·구매를 판단하고 업체를 추천한 뒤 ERP 견적요청을 만드는 에이전트(오케스트레이터 + 하위 에이전트, Bedrock, EKS, 서울 리전)를 설계 단계에서 계산한다. AWS를 호출하지 않고, 토큰·호출 흐름·트래픽은 가정값이며 **품질은 측정하지 않았다(비용 차이만)**. 요율은 [2026-11-15 사본](../references/aws-price-list-apn2-2026-11-15.json)과 [추가 요율 기록](scenarios/procurement-agent-rates.json), 호출 흐름은 [공용 모형](scenarios/procurement_agent.py)이다. InfraFit으로 넘길 내용은 [전달 요약](042-050-infrafit-handoff.md)에 있다.

- [042 · 모델 구성과 규칙 전처리](042-model-mix-rule-preprocessing/README.md) — 경량 + 폴백 구성은 대체 비율 66.7%까지 전부 상위보다 쌈. 규칙 전처리 40%의 절감은 7.1%. [평가셋 형식](042-model-mix-rule-preprocessing/evalset-format.md) 정의
- [043 · 에이전트 호출 구조와 하위 결과 전달](043-agent-call-structure/README.md) — 트리는 호출 2.5배지만 요약 전달이면 단일·전체보다 16% 쌈. 결과 ID 전달은 200건에서 72~77% 절감. Haiku 4.5에서는 트리의 작은 문맥이 캐시되지 않음
- [044 · 멀티턴 컨텍스트 압축](044-multiturn-context-compression/README.md) — 10턴 누적은 1턴의 35배. 요약(4,000토큰 / 20메시지)은 매 호출 실행돼 7턴째에야 이득, 캐싱과 함께 쓰면 캐싱만의 3.2배
- [045 · 업체 벡터 검색·로그 검색 저장소](045-search-log-store/README.md) — 작은 규모는 pgvector + CloudWatch Logs가 최저(23.78 USD/월). 운영 부담을 넣으면 EC2 직접 운영이 관리형보다 비쌈(16/18 조합)
- [046 · EKS 네트워크 경로와 고정비](046-eks-network-fixed-cost/README.md) — 하루 1,000건에도 Bedrock 트래픽은 월 14.5 GB라 인터페이스 엔드포인트의 비용 근거 없음. S3 게이트웨이만 두는 구성이 최저. 1 AZ 고정비 448 USD/월

- [047 · pgvector와 Elasticsearch의 벡터 검색 지연·재현율](047-vector-search-latency/README.md) — 045의 지연 측정 계획을 로컬 Docker로 실행(합성 벡터 5만 / 20만 개). 지연은 두 엔진 모두 동시 1에서 p95 7 ms 아래라 선택 기준이 못 됨. pgvector 재현율은 0.81~0.87에 머물러 H1 기각(원인 미확인), 메모리 1 GiB 제한에도 p95는 그대로라 H3 기각

- [048 · pgvector HNSW 재현율이 낮았던 원인](048-pgvector-recall-cause/README.md) — 047의 후속. 원인은 색인 생성 시 ef_construction 64가 작았던 것. 200이면 재현율 0.974, 400이면 0.997(색인 크기 같음, 생성 시간 2배 / 4배). m을 올리는 것은 효과 없음. 병렬 생성은 실행마다 재현율이 달라짐

- [049 · 용어 처리 단계의 비용](049-term-unification/README.md) — 사전 일치 → 규칙 → 임베딩 → 작은 AI의 네 단계에서 요청 1건의 용어 처리 비용은 0.0015 USD로 요청 LLM 비용의 2.7%(H3 지지). 확정 결과를 저장하면 월 1 USD 미만, 명부 20만 곳의 표현을 한 번 임베딩해도 1 USD 미만. 단어 벡터 1,000행에서는 pgvector 플래너가 HNSW 색인을 쓰지 않음(정확 검색 5 ms). 임베딩 묶음의 정확도 부분(H1·H2 기각)은 주제에서 벗어나 요약만 남기고 저장소에서 뺌

- [050 · 업체 명부·카드 수집 비용](050-vendor-directory-card-cost/README.md) — 카드 1개는 배치 0.0051 / 실시간 0.0101 USD이고 업체당 월 0.15회만 조회돼도 미리 만드는 쪽이 쌈. 범위 5,000곳의 유지비는 월 8 USD인데 범위 밖 요청 10%를 질문할 때 수집하면 147 USD가 더 듦(H1 기각). 범위 5,000곳 + 질문 시 수집(154.72)과 전체 10만 곳 사전 구축(153.22)은 차이 1% 미만. 범위 밖 요청의 대기는 중앙값 273초. 공장등록 전체 수집은 2,000 ~ 3,500건으로 개발계정 한도 안

기존 실험의 적용 해석: [020](020-bedrock-token-caching/README.md) · [038](038-retry-duplicate-cost/README.md) · [039](039-worker-scale-to-zero/README.md) · [041](041-chatbot-result-size/README.md)에 "수리·구매 에이전트 적용" 절을 추가했고, [002](002-ebs-rule-robustness/README.md) · [013](013-peak-rollback/README.md) · [031](031-container-runtime-cost/README.md)에는 노드·파드 크기 조정을 배포 후 실측으로 미룬다고 적었다.

#### 042~050 테스트 기록 (2026-11-28, Windows 11, Python 3.14.7)

| 실험 | 단위 테스트 | `result.json` 재현 |
|---|---|---|
| scenarios (공용 모형) | 11개 통과 | 해당 없음 |
| 042 | 7개 통과 | 테스트 안에서 재실행·일치 |
| 043 | 6개 통과 | 테스트 안에서 재실행·일치 |
| 044 | 7개 통과 | 테스트 안에서 재실행·일치 |
| 045 | 6개 통과 | 테스트 안에서 재실행·일치 |
| 046 | 7개 통과 | 테스트 안에서 재실행·일치 |
| 047 (로컬 Docker 실측) | 8개 통과 | 저장된 측정값에서 재계산·일치 |
| 048 (로컬 Docker 실측, 2026-11-29) | 8개 통과 | 저장된 측정값에서 재계산·일치 |
| 049 (계산, 2026-11-29) | 6개 통과 | 테스트 안에서 재실행·일치. 단계별 비율은 `inputs.json`의 고정 입력(정확도 실험의 코드·원자료는 저장소 밖) |
| 050 (2026-11-29) | 11개 통과 | 테스트 안에서 재실행·일치 |

### 실제 프로젝트 비용 최적화 후보: Spot · 요청당 총비용 · gp2→gp3 (051~055)

실제 프로젝트(제조 구매 에이전트, EKS 서울)의 비용 최적화 세 가지를 InfraFit 규칙 후보로 옮기기 위한 실험이다. AWS 자원은 만들거나 바꾸지 않았다. InfraFit으로 넘길 내용은 [전달 요약](051-053-infrafit-handoff.md)에 있다.

- [051 · Spot 실제 할인율과 회수 영향](051-spot-discount-interruption/README.md) — Spot 가격 이력 조회 권한이 없어 공개 자료로 대체(실측 아님, 90일·AZ별 미실행). t3.medium 할인율은 Advisor 59% / 현재 가격 67.5%로 046 가정 60%와 비슷. 통합 테스트 노드를 Spot으로 돌리면 실제 프로젝트 조건에서 약 10 USD 절감(할인율 40~70% 어디든 6.7~11.7 USD). 로컬 minikube 회수 시뮬레이션: drain이면 요청 실패 0~1건, 예고 없이 노드가 사라지면 약 50초 동안 요청 4분의 1 실패. 체크포인트 작업은 마지막 체크포인트부터 재개
- [052 · 요청 1건당 총비용 배분](052-request-unit-cost-allocation/README.md) — 요청이 적으면 "요청 1건당 총비용"은 사실상 고정비 ÷ 요청 수다(046 기준 평일 20건이면 82%가 고정비). 일별 배분(A)은 주말·0건인 날 값을 못 내고 고정비 26%를 빠뜨린다. 화면은 변동비 + "월 고정비(N건 기준)" 분리 표시(C), 월 보고서는 기간 배분(B) 추천. 고정비 몫 = LLM 비용이 되는 요청 수는 046 기준 평일 105.5건, 실제 프로젝트 추정값으로는 14.5~30.2건
- [053 · gp2 → gp3 전환 판정 경계](053-ebs-gp2-to-gp3-boundary/README.md) — 기본 gp3는 모든 크기에서 20% 싸지만 gp2의 처리량(128·250 MiB/s)을 덮지 못한다. 같은 성능을 사면 절감률 5~19%, 171~250 GiB(gp2 처리량 버스트 구간)와 1~6 GiB는 오히려 비쌈. 1,000 GiB 초과는 사용 기록 없으면 판단 보류. InfraFit `ebs_monthly()`와 금액 일치

- [054 · Spot 회수 복구 설정: 노드가 남는 회수와 이미지 재다운로드](054-spot-reclaim-recovery-settings/README.md) — 051의 후속(로컬 minikube 실측). 노드 객체가 남으면 웹 대체 파드가 허용 시간 300초(기본값)에서 345~350초, 30초에서 74~82초 뒤에 뜸. 요청 실패(약 45초)는 노드 NotReady 판정이 정해 허용 시간으로 줄지 않음. `podFailurePolicy`를 쓴 작업은 노드가 돌아올 때까지 재시작 안 됨(빼면 약 80초). 이미지 캐시가 없으면 파드 시작이 2 MB 3.5초, 40 MB 7.5초 늘어남

- [055 · EKS Spot 회수 실측: 노드 객체 삭제 시점과 2분 예고](055-eks-spot-reclaim/README.md) — 054의 후속(서울 EKS 실측, 약 0.5 USD, 측정 후 삭제). 관리형 노드 그룹에서 `terminate-instances`로 회수해도 노드 객체가 28~36초에 지워지고 웹 대체 파드는 5초 안에 Ready(허용 시간 300초인데도). 2분 예고(FIS)에서는 종료 처리기 없이도 노드를 미리 비워 요청 실패 0~1번. 054의 "노드가 남는 회수"는 이 구성에서 나오지 않음. 새 노드 Ready 39~150초, 이미지 받기(public ECR) 3.9~4.4초

#### 051~055 테스트 기록 (2026-12-07, Windows 11, Python 3.14.7)

| 실험 | 단위 테스트 | `result.json` 재현 |
|---|---|---|
| 051 (공개 가격 + 로컬 minikube 실측) | 7개 통과 | 테스트 안에서 재계산·일치. 회수 시뮬레이션(`measure.py`)은 drain 2회·예고 없음 2회(메모리 부족으로 3회 → 2회), 테스트는 저장된 `measurement.json`의 기록만 검사. Docker 29.8.2, minikube v1.39.0, Kubernetes v1.37.0. 90일 가격 이력은 미실행(권한 없음) |
| 052 (합성 계산) | 7개 통과 | 테스트 안에서 재실행·일치 |
| 053 (계산) | 8개 통과 | 테스트 안에서 재실행·일치. InfraFit 가상환경으로 `ebs_monthly()` 대조 재실행·일치 |
| 054 (로컬 minikube 실측) | 7개 통과 | 저장된 `measurement.json`에서 재계산·일치. 회수 6회(허용 시간 300·30초 × 3), 파드 시작 12회, 사후 작업 측정 2회 |
| 055 (서울 EKS 실측) | 5개 통과 | 저장된 `measurement.json`에서 재계산·일치. 회수 6회(X·F 각 3), 계정 ID·인스턴스 ID·노드 이름 없음 확인 |

### LLM이 만든 조회 쿼리의 재사용 (056)

실제 프로젝트의 에이전트가 만드는 조회 쿼리를 어디에 저장해야 LLM 호출이 더 줄어드는지 본다. AWS와 LLM을 호출하지 않았다.

- [056 · 생성 쿼리 재사용: 매일 비우는 캐시와 DB 저장](056-generated-query-reuse/README.md) — 하루 20건·9일 기준 쿼리 생성 호출은 재사용 없음 900회, 매일 비움 638회, 아침에 파일에서 20개 채움 543회, DB에 계속 쌓음 177회. 36개 조건 모두 DB 저장이 가장 적었고, 스키마가 매일 바뀌거나 파일에 거의 모든 키를 담으면 차이가 10% 안팎으로 줄어든다(사후 분석). **재사용률 80%는 스펙 종류가 적은 닫힌 자료에서 나온 값**이고, 가정한 분포에서 스펙을 100 → 10,000개로 늘리면 78~81% → 2~39%로 떨어진다(사후 분석). 아침에 LLM으로 다시 채우면 호출은 오히려 늘고 대기만 아침으로 옮겨진다. PostgreSQL 조회 p95는 최악 27 ms로 10 ms 기준은 넘었지만 스펙 1개 조회 13.56초의 0.2%. 재사용한 쿼리의 결과가 같은지는 재지 않았고 실제 로그의 반복률도 없어 도입은 판단 보류

#### 056 테스트 기록 (2026-12-28, Windows 11, Python 3.14.7, Docker 29.8.2)

| 실험 | 단위 테스트 | `result.json` 재현 |
|---|---|---|
| 056 (시뮬레이션 + 로컬 Docker 실측) | 17개 통과 | 테스트 안에서 재실행·일치(사후 분석 포함, 약 20~35초). 저장소 실측은 저장된 `measurement.json`의 기록·정리 확인만 검사. 사후 측정 1회(`measurement_posthoc.json`) |

### 스펙 값 변환: 규칙 코드와 LLM (058)

- [058 · 단순한 값은 코드가, 나머지만 LLM이](058-rules-before-llm/README.md) — 제조사 사양표 380개와 카탈로그 438개로 전부 LLM(Haiku 5.5)과 코드 먼저를 비교(LLM 실측 0.78 USD)하고, 로컬 PostgreSQL 작업 표로 한도·실패·강제 종료를 시험. **코드를 먼저 써도 조용한 오답이 늘지 않았고(표·카탈로그 모두 통과), 묶음까지 함께 쓰면 호출이 51.2% 줄었다.** 정답 120개를 확인해 고친 뒤에도 판정은 같다

[최종 연구 보고서](../FINAL-REPORT.md)에서 001~015와 [InfraFit MVP](../infrafit/README.md)의 검증 범위를 함께 볼 수 있다. [InfraFit 개발 전 연구 기록](infrafit-predevelopment-review.md)은 개별 실행과 후속 검증의 맥락을 보존한다.

미확인 과금 규칙을 작은 테스트 파이프라인으로 확인하는 [025](025-billing-rule-probe/README.md)는 실행을 마쳤다. 실행 후 24시간 시점까지 Cost Explorer를 4회 조회했으나 청구 사용량이 아직 반영되지 않아 **반영 대기**로 기록했다. 판정은 반영 후에 한다. 실험 자원은 계정 소유자의 승인을 받아 2026-11-15에 모두 삭제했다(025 README에 기록). 실제 계정 데이터로 InfraFit 기준값을 다시 정하는 [수집·재설정 계획](real-account-calibration-plan.md)은 승인됐다. 하지만 실제 프로젝트 사용량이 없어 아직 데이터를 수집하지 않았다. 계획의 8장에 수집·변환 명령을 구체적으로 적었다.

- [InfraFit 실제 AWS 출력 변환·수집·보고서](../infrafit/README.md#실제-aws-출력-변환기-convertpy) — `convert.py`(AWS 응답 → 입력 형식), `collect.py`(읽기 전용 수집, 드라이런·가짜 aws 테스트만), `--report`(HTML·Markdown). 모두 합성 응답으로만 검증했다
- [Terraform 주소 ↔ 실제 자원 ID 자동 연결 설계](terraform-state-linking-plan.md) — `terraform show -json`에서 주소와 ID만 읽는 규칙과 합성 state 테스트. 실제 state로는 미확인

실제 실행한 실험만 문서의 상대 링크와 함께 이 목록에 등록합니다. 관련 [Studies](../studies/README.md) 학습 문서와 실험 문서를 상호 연결해 학습 근거와 재현 경로를 찾을 수 있도록 합니다.
