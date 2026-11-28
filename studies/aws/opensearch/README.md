# Amazon OpenSearch Service 비용 산정 01 — Serverless OCU 최소치와 관리형 도메인 상시 요금

[AWS 서비스 목차](../README.md) · [누수 패턴 방법 노트](../../methods/cost-leak-patterns.md)

> 검색·벡터 저장소를 거의 쓰지 않는 개발 환경에서도 월 수백 USD가 나오는 이유는 무엇이고, 어떤 배포 방식을 고르면 쓰지 않는 시간의 비용을 줄일 수 있는가?

요율은 **AWS Price List 서울 리전(ap-northeast-2) 온디맨드 공개 요율**([2026-11-15 사본](../../../references/aws-price-list-apn2-2026-11-15.json), AmazonES 게시일 2026-11-12)이고, 작업량은 가상 값입니다. 한 달은 730시간으로 계산합니다.

## 1. 과금 단위

| 배포 방식 | 과금 항목 | 계량 방식 | 서울 요율 |
|---|---|---|---|
| Serverless (Classic 컬렉션) | 색인·검색 OCU | 컬렉션 그룹 단위, 초 단위 정밀도의 OCU-시간. **최소 2 OCU로 과금**. 개발·테스트 구성은 색인 0.5 + 검색 0.5 OCU | 색인 0.293, 검색 0.293 USD/OCU-시간 |
| Serverless (NextGen 컬렉션) | 색인·검색 OCU | 최소 OCU 없음. **10분간 요청이 없으면 0으로 줄어듦** | 오퍼에서 Classic과 구분되지 않음 → 같은 행을 쓴다고 가정(**미확인**) |
| Serverless 공통 | 관리형 저장 | 저장된 데이터 GB-월 | 0.026 USD/GB-월 |
| Serverless 공통 | 수집 파이프라인 OCU | OCU-시간 | 0.266 USD/OCU-시간 |
| 관리형 도메인 | 인스턴스 | 가용 상태인 인스턴스 시간. **중지 기능 없음, 과금을 멈추려면 도메인 삭제** | t3.small 0.056, m7g.large 0.166 USD/시간 |
| 관리형 도메인 | EBS gp3 | 프로비저닝한 GB-월 | 0.1391 USD/GB-월 |

- OCU 1개는 메모리 6 GiB와 그에 맞는 CPU·저장 캐시입니다.
- 컬렉션 그룹의 최소 OCU는 0으로 둘 수 있습니다. 단, **벡터 검색 컬렉션은 검색·시계열 컬렉션과 OCU를 공유하지 않으므로** 벡터 컬렉션을 하나 더 만들면 별도 OCU가 붙습니다.
- 관리형 도메인의 Multi-AZ with Standby는 추가 요금이 없지만, 대기 노드 인스턴스 자체는 과금됩니다.

## 2. 가상 예제 — 하루 2시간 쓰는 개발용 검색

개발 팀이 근무일에 하루 약 2시간(월 60시간) 색인·검색을 하고 데이터는 10 GB라고 가정합니다.

| 구성 | 계산 | 월 비용 |
|---|---|---:|
| Classic 컬렉션(최소 2 OCU 상시) | 2 × 0.293 × 730 | **427.78 USD** |
| Classic 개발·테스트 구성(0.5 + 0.5 OCU) | 1 × 0.293 × 730 | 213.89 USD |
| NextGen 컬렉션(사용 시간만 2 OCU, 요율 동일 가정) | 2 × 0.293 × 60 + 10 × 0.026 | 35.42 USD |
| 관리형 도메인 t3.small 1대 + gp3 10 GB | 0.056 × 730 + 10 × 0.1391 | 42.27 USD |
| 관리형 도메인 m7g.large 2대 + gp3 20 GB씩 | 2 × 0.166 × 730 + 40 × 0.1391 | 247.92 USD |

- Classic 컬렉션은 쓰지 않는 670시간에도 최소 OCU가 과금됩니다. 비용의 86%(670/730)가 유휴 시간 몫입니다.
- NextGen의 실제 비용은 "10분 비활성 후 0" 규칙 때문에 사용 구간마다 최대 10분이 더해집니다. 하루 사용 구간이 여러 번 끊기면 그만큼 늘어납니다.
- 관리형 도메인은 중지가 없으므로 개발용이라도 상시 비용입니다. 일정 기반 중지로 줄일 수 없고, 삭제·재생성(스냅샷 복원) 절차가 필요합니다.

## 3. 낭비가 생기는 조건과 판단 근거

1. **유휴 Classic 컬렉션**: 검색 요청이 거의 없는데 최소 OCU를 계속 내는 경우입니다. 판단에는 컬렉션 종류(Classic/NextGen), 컬렉션 그룹 구성, 시간대별 OCU 사용량(CloudWatch `IndexingOCU`·`SearchOCU`)이 필요합니다.
2. **벡터 컬렉션을 따로 만듦**: OCU 공유가 안 되므로 바닥 비용이 하나 더 생깁니다. 같은 그룹에 넣을 수 있는 컬렉션인지 확인합니다.
3. **개발용 관리형 도메인 상시 운영**: 인스턴스 수·유형과 사용 시간대를 확인합니다. 데이터를 다시 색인하는 비용과 시간이 삭제·재생성의 대가입니다.
4. 성능 요구(지연 p95, 동시 질의 수)를 모르면 OCU 축소나 인스턴스 축소는 **판단 보류**입니다.

## 4. 확인 문제

1. Classic 컬렉션 하나를 만들고 한 번도 쓰지 않으면 한 달에 얼마가 나오나요?
2. 검색 컬렉션 1개와 벡터 컬렉션 1개를 Classic으로 만들면 최소 OCU는 어떻게 되나요?
3. 관리형 도메인을 주말 동안 멈춰 비용을 줄일 수 있나요?

## 5. 확인 범위와 다음 질문

OCU 최소치·초 단위 정밀도·컬렉션 그룹·벡터 공유 제한, NextGen의 0 축소, 관리형 도메인의 중지 불가는 공식 문서에서 확인했습니다. NextGen OCU 요율이 Classic과 같은지는 오퍼에서 구분되지 않아 **미확인**이며 `missing` 목록에 있습니다. 실제 OCU 자동 확장 패턴과 질의 지연은 측정하지 않았습니다.

> 다음 질문: Bedrock Knowledge Base의 벡터 저장소로 OpenSearch Serverless를 쓸 때 최소 비용은 챗봇 전체 비용에서 몇 %인가? → [실험 030](../../../experiments/030-hidden-minimum-charges/README.md)

## 공식 참고 자료

확인일은 **2026-11-15**입니다.

| 자료 | 확인 범위 |
|---|---|
| [Amazon OpenSearch Service pricing](https://aws.amazon.com/opensearch-service/pricing/) | Serverless OCU 과금, 최소 2 OCU, 개발·테스트 0.5 OCU, 관리형 저장, 인스턴스 시간 과금 |
| [Managing capacity limits for Amazon OpenSearch Serverless](https://docs.aws.amazon.com/opensearch-service/latest/developerguide/serverless-scaling.html) | OCU 정의(6 GiB), 컬렉션 그룹 최소 OCU 0, 벡터 컬렉션 OCU 비공유, NextGen 10분 비활성 축소 |
| [Multi-AZ with Standby](https://docs.aws.amazon.com/opensearch-service/latest/developerguide/managedomains-multiaz.html) | 추가 요금 없음 |
| [AWS Price List — AmazonES ap-northeast-2](https://pricing.us-east-1.amazonaws.com/offers/v1.0/aws/AmazonES/current/ap-northeast-2/index.json) | 서울 요율, 게시일 2026-11-12 |

## 확인 문제 정답과 해설

1. 최소 2 OCU × 0.293 × 730 = 427.78 USD입니다. 개발·테스트 구성이면 213.89 USD입니다. 저장 데이터가 없으면 저장 요금은 0입니다.
2. 벡터 컬렉션은 OCU를 공유하지 못하므로 검색용과 벡터용 최소치가 각각 붙습니다. 정확한 그룹별 최소치는 구성에 따라 다르므로 콘솔의 용량 설정을 확인해야 합니다.
3. 없습니다. 관리형 도메인에는 중지 기능이 없어 삭제해야 과금이 멈춥니다. 대신 스냅샷에서 복원하는 시간과 재색인 부담을 계산에 넣어야 합니다.

## 추가(2026-11-28) — 직접 운영 Elasticsearch, 관리형, Serverless, pgvector 비교

> "관리형 OpenSearch가 비싸서 EC2에 Elasticsearch를 직접 올린다"는 판단은 무엇을 빼고 한 계산인가?

**네 가지 선택과 과금 단위**(서울, [2026-11-15 사본](../../../references/aws-price-list-apn2-2026-11-15.json), 730시간):

| 선택 | 상시 비용 | 저장 | 사용량 비용 | 사람이 하는 일 |
|---|---|---|---|---|
| Elasticsearch on EC2 (m7g.large 1대) | 73.22 USD | EBS gp3 0.0912 USD/GB-월 + 스냅샷(S3) | 없음 | 설치, 버전 패치, 스냅샷·복구, 디스크 증설, 장애 대응 전부 |
| 관리형 OpenSearch (m7g.large.search 1대) | 121.18 USD | gp3 0.1391 USD/GB-월 | 없음 | 버전 업그레이드 승인, 용량 조정 |
| OpenSearch Serverless | 최소 OCU(이중화 2 OCU = 427.78 USD, 컬렉션 유형이 벡터와 검색·시계열로 나뉘면 각각) | 0.026 USD/GB-월 | 부하에 따라 OCU 증가 | 거의 없음 |
| pgvector (이미 있는 RDS PostgreSQL) | 추가 없음(인덱스가 메모리에 안 맞으면 인스턴스 상향) | gp3 0.131 USD/GB-월 | 없음 | 인덱스 생성·파라미터 조정. 로그 검색은 못 함 |

EC2와 관리형의 인스턴스 차액은 월 47.96 USD입니다.

**운영 부담을 비용 항목으로 넣습니다.** 직접 운영은 요금표에 없는 시간이 듭니다. `운영 비용 = 월 운영 시간 × 시간당 인건비`로 두면, 차액 47.96 USD는 시간당 30 USD 기준 **한 달 1.6시간**이면 사라집니다. 분기에 한 번 버전 패치(3시간), 스냅샷 복구 연습(2시간), 디스크 알람 대응만 해도 넘는 값입니다. 운영 시간을 0으로 볼 수 있는 경우(이미 자동화가 있고 같은 팀이 다른 클러스터도 운영)에만 EC2가 쌉니다. 운영 시간 기록이 없으면 "EC2가 싸다"는 **판단 보류**입니다.

**벡터는 생각보다 작습니다.** 1,024차원 float32 벡터 하나는 4,096바이트이고 HNSW 인덱스를 포함해 1.5배로 잡아도 50만 개가 약 2.9 GB입니다. 이 정도는 이미 있는 PostgreSQL에 들어갑니다. 벡터 검색 때문에 검색 클러스터를 따로 두는 것은, 지연·재현율 요구가 pgvector로 안 될 때만 근거가 있습니다.

**가상 예시.** 벡터 5만 개(0.29 GB), 로그 하루 1 GB · 보존 30일, 운영 인건비 30 USD/시간(EC2 월 4시간, 관리형 1시간):

| 구성 | 월 USD |
|---|---:|
| pgvector + CloudWatch Logs(수집 0.76 USD/GB) | 23.78 |
| 관리형 OpenSearch 1대 | 156.45 |
| Elasticsearch on EC2 1대 | 197.43 |
| Serverless 이중화(벡터 + 로그 컬렉션, 4 OCU) | 856.35 |

로그가 하루 8~10 GB를 넘으면 CloudWatch Logs 수집 요금이 검색 노드 한 대 값보다 커져 순위가 바뀝니다([실험 045](../../../experiments/045-search-log-store/README.md)).

**낭비 판단 자료.** 벡터 수·차원, 로그 하루 수집량과 보존 기간, 검색 지연·재현율 요구, 직접 운영에 쓴 시간(패치·백업·장애), 가용성 요구(1노드로 되는지). 성능 요구와 운영 시간을 모르면 저장소 변경은 **판단 보류**입니다.

**확인 문제.** (1) EC2 직접 운영에 한 달 1시간만 쓴다면(30 USD/시간) 관리형 1대보다 싼가요(관리형도 1시간, 저장 차이는 무시)? (2) 768차원 벡터 100만 개의 크기는(HNSW 1.5배)?

**해설.** (1) EC2 73.22 + 30 = 103.22, 관리형 121.18 + 30 = 151.18 USD로 EC2가 쌉니다. 운영 시간이 같다면 차액 47.96 USD가 그대로 남습니다. 쟁점은 "정말 같은 시간이 드는가"입니다. (2) 768 × 4 × 1.5 × 1,000,000 = 4.6 GB(약 4.29 GiB)입니다.

| 공식 자료 (확인일 2026-11-28) | 확인 범위 |
|---|---|
| [AWS Price List — AmazonES](https://pricing.us-east-1.amazonaws.com/offers/v1.0/aws/AmazonES/current/ap-northeast-2/index.json) · [AmazonEC2](https://pricing.us-east-1.amazonaws.com/offers/v1.0/aws/AmazonEC2/current/ap-northeast-2/index.json) · [AmazonRDS](https://pricing.us-east-1.amazonaws.com/offers/v1.0/aws/AmazonRDS/current/ap-northeast-2/index.json) | 사본(2026-11-15)의 인스턴스·저장·OCU 요율 |
| [Managing capacity limits for Amazon OpenSearch Serverless](https://docs.aws.amazon.com/opensearch-service/latest/developerguide/serverless-scaling.html) | 벡터 컬렉션의 OCU 비공유, 최소 OCU(2026-11-15 확인 내용 재사용) |

운영 시간과 인건비는 가정값이며 측정하지 않았습니다. 검색 지연·재현율 비교는 하지 않았습니다(측정 계획은 실험 045에 있음).
