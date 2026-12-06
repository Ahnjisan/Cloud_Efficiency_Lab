# InfraFit 전달 요약 — 실험 051~053 (Spot · 요청당 총비용 · gp2→gp3)

[실험 목차](README.md) · [051](051-spot-discount-interruption/README.md) · [052](052-request-unit-cost-allocation/README.md) · [053](053-ebs-gp2-to-gp3-boundary/README.md) · [054](054-spot-reclaim-recovery-settings/README.md) · [055](055-eks-spot-reclaim/README.md) · [이전 전달 요약 042~050](042-050-infrafit-handoff.md)

실제 프로젝트(제조 구매 에이전트, EKS 서울)의 비용 최적화 세 가지 — 통합 테스트 노드 Spot, 요청 1건당 총비용(LLM + 인프라), gp2→gp3 전환 판정 — 를 InfraFit의 규칙·구성 요소·시나리오로 옮길 때 필요한 것을 정리한다. 로그 보관 규칙 `logs.retention`(R-LOG-2, Lab 034)은 이미 있어 범위 밖이다. 여기의 규칙은 전부 **후보**이며 기준값은 **임시값**이다. 051의 가격은 **공개 자료(실측 아님)**, 051의 회수 영향은 로컬 minikube 실측, 052·053은 합성 계산이다.

## 1. 판정 규칙 후보와 기준값

| 후보 ID (rule_id 제안) | 입력 필드 (기존 필드 재사용 우선) | 조건과 판정 | 기준값(임시) | 근거 | 보류 조건 |
|---|---|---|---|---|---|
| C-SPOT-1 `ec2.spot_test_nodes` | `environments`(`name`, `environment`, `work_hours_per_month`) + `ec2`(`instance_type`, `count`, `spot_count`, `spot_discount`). 새 필드: `interruption_tolerant`(참·거짓), `termination_handler`(참·거짓), `spot_hours_per_month` | 개발·테스트 환경 + 온디맨드 + 중단 허용 + 종료 처리기 있음 → **변경 검토 후보**(절감 = Spot 시간 × 온디맨드 요율 × 할인율 − 예상 회수 × 재실행 시간 × 대수 × 요율). 운영·시연 환경 → **유지**. 종료 처리기 없음 → **판단 보류**(예고 없는 회수는 요청 약 25%가 약 50초 실패). 중단 허용 여부 모름 → **판단 보류** | 할인율 0.59(Advisor t3.medium), 범위 0.40~0.70. 회수 상한 0.05/월(<5% 구간). 재실행 1시간 | 051: 실제 프로젝트 조건 절감 9.8~11.2 USD(전체 36.61의 27%). drain 실패 0~1건, 예고 없음 실패 구간 47~55초 | 환경 구분·중단 허용 여부 없음 |
| C-SPOT-2 `ec2.spot_discount_source` | `ec2.spot_discount` + 새 필드 `spot_discount_source`(`assumed` / `public` / `measured`) | 할인율이 `assumed`·`public`이면 **보고**(금액에 "가정" 표시, 실측 출처 안내). `measured`(Spot 가격 이력·청구)면 그대로 씀 | 공개 자료 t3.medium 현재 67.5% / Advisor 59%. 046 가정 60%는 그 사이 | 051 | — (보고만) |
| C-SPOT-3 `k8s.spot_job_checkpoint` | 새 구역 `spot_jobs`: `name`, `on_spot`, `expected_runtime_min`, `checkpoint_interval_min`(없으면 `null`) | Spot 노드의 작업이 체크포인트 없이 `expected_runtime_min` ≥ 30분 → **보고**(회수되면 처음부터 다시). 체크포인트 간격 ≤ 10분 → **유지** | 30분, 10분(임시) | 051: 체크포인트 작업은 4회 모두 마지막 체크포인트부터 재개(잃은 단계 ≤ 간격), 없는 작업은 4회 모두 0부터 | 작업 시간 모름 |
| C-SPOT-4 `k8s.spot_toleration_seconds` | 새 구역 `spot_workloads`: `name`, `on_spot`, `kind`(deployment / job), `replicas`, `toleration_seconds`(NoExecute unreachable·not-ready, 없으면 기본 300), `pod_failure_policy_disruption_ignore`(참·거짓), `termination_handler` | Spot 노드의 Deployment가 허용 시간 ≥ 120초 → **보고**(노드가 남는 회수에서 대체 파드가 약 허용 시간 + 45초 뒤에 뜸, 30~60초 권장). Spot 노드의 Job이 `podFailurePolicy`로 DisruptionTarget을 무시하고 종료 처리기가 없음 → **보고**(노드가 돌아올 때까지 재시작 안 됨). 종료 처리기 있음 → **유지**. 값 모름 → **판단 보류** | 허용 시간 120초(임시), 권장 30~60초 | 054: 300초 → 345~350초, 30초 → 74~82초. 요청 실패 약 45초는 두 설정 같음. `podFailurePolicy` 작업은 450초 안에 재시작 0/6, 빼면 78~80초(사후 2회) | 노드가 남는지 — **055 EKS 실측: 관리형 노드 그룹에서는 남지 않음**(아래) |
| C-SPOT-4 보정 (055) | `spot_workloads`에 `node_lifecycle`(eks-managed / self-managed / karpenter / unknown) 추가 제안 | `eks-managed`이면 허용 시간 판정은 **유지**(참고로만 표시). 예고 없는 `terminate-instances`에서도 노드 객체가 28~36초에 지워지고 웹 대체 파드가 5초 안에 Ready, `podFailurePolicy` 작업도 15~22초에 재시작했다. 2분 예고에서는 관리형 노드 그룹이 종료 처리기 없이 노드를 비워 요청 실패 0~1번(≤ 0.13%). `self-managed`·`unknown`이면 054 판정 그대로 | — | 055: 서울 EKS 1.37, t4g.medium, X·F 각 3회 | Karpenter·자체 관리 노드 그룹은 미측정. 운영체제가 정리할 틈 없는 장애는 미측정 |
| C-UNIT-1 `llm.request_total_cost` | `analyze llm`의 `per_request_usd` + 새 구역 `infra_costs`(`period`, `fixed_usd`, `variable_usd`, 태그 출처) + 요청 수(`requests_total`, `requests_succeeded` — `convert phoenix`의 turn_id/request_id 묶음) | **보고**: 변동비/성공 요청과 "고정비 X USD(N건 기준 건당 Y)"를 따로 낸다(방식 C). 기간 단위 비용(방식 B)은 보고서용. 고정비 몫 ≥ 50%면 "요청 수가 적어 단위 비용이 고정비에 좌우됨" 문구. 성공 요청 0건 → 단위 비용 "해당 없음", 고정비만. 일별 배분(방식 A)은 쓰지 않음 | 고정비 몫 50%(임시) | 052: 046 기준 평일 20건이면 82%가 고정비. 방식 A는 주말 고정비 26%를 빠뜨리고 변동계수 64%(평일 5건) | 인프라 비용의 태그·고정/변동 구분 없음, 요청 수 없음 → **판단 보류** |
| C-EBS-1 `ebs.gp2_to_gp3` | 기존 `volumes[]`(`type`, `size_gib`) + 새 선택 필드 `observed_peak_iops`, `observed_peak_mibps` | 맞춘 gp3 금액 ≥ gp2 → **유지**(`ebs-gp3-no-saving`). 사용 기록 없고 gp2 기준 IOPS > 3,000(1,000 GiB 초과) → **판단 보류**(`ebs-gp3-usage-missing`). 맞출 성능 ≤ 3,000 IOPS·125 MiB/s → **변경 검토 후보**(`ebs-gp3-base-covers`). 그 밖 → **변경 검토 후보**, gp3 IOPS·처리량 지정값 함께 표시(`ebs-gp3-with-provisioned`) | 여유 1.2배(gp2 한계 상한). 절감 최소 비율은 두지 않음(10%는 참고) | 053: 사용 기록 없으면 1~6 GiB와 171~250 GiB는 유지, 1,001 GiB 이상 보류, 나머지 후보(절감률 0.08~19%). 기본 gp3만 쓰면 항상 20% 절감. InfraFit `ebs_monthly()`와 금액 일치 | 처리량 사용 기록이 없으면 gp2 최대치로 맞춤(보수적) |

## 2. 새 설계 구성 요소와 과금 수식

요율은 서울. 월 = 730시간.

| 구성 요소 | 입력 | 수식 | 요율 | 비고 |
|---|---|---|---|---|
| `ec2` (Spot, 기존 확장) | 유형, 대수, Spot 대수, Spot 할인율 또는 Spot 시간 가격, Spot 사용 시간 | 온디맨드 시간 × 요율 + Spot 시간 × (Spot 가격 또는 요율 × (1 − 할인율)) + 예상 회수 횟수 × 재실행 시간 × 대수 × 요율 | t3.medium 0.052 / t3a.medium 0.0468 / t4g.medium 0.0416(온디맨드). Spot 현재 0.0169 / 0.0179 / 0.0188(공개 자료, 2026-12-07) | 예상 회수 횟수 = Spot 시간 ÷ 730 × 회수 빈도 구간 상한(Advisor <5% → 0.05) |
| `ebs` gp2→gp3 | 크기, gp2 여부, 관측 최대 IOPS·MiB/s(선택) | gp3 = 크기 × 0.0912 + max(0, IOPS − 3,000) × 0.0057 + max(0, MiB/s − 125) × 0.0456. 맞출 IOPS = 관측 × 1.2(없으면 gp2 최대: 1,000 GiB 미만 3,000, 이상 3 × 크기, 상한 16,000), MiB/s = 관측 × 1.2(없으면 170 GiB 이하 128, 초과 250), 둘 다 gp2 한계를 넘지 않음 | gp2 0.114, gp3 0.0912, IOPS 0.0057, 처리량 0.0456 | InfraFit `ebs_monthly()`와 금액 일치(053 픽스처 10건) |
| `request_unit_cost` | 기간 인프라 비용(고정·변동 구분), 기간 성공·전체 요청 수, 요청당 LLM 비용 | 변동비/성공 = (LLM + 변동 인프라) × 전체 요청 ÷ 성공 요청. 고정비 몫 = 기간 고정비 ÷ 성공 요청. 기간 단위 비용(B) = 둘의 합 | — | 0건이면 "해당 없음" + 고정비 금액만. 고정비 몫 ≥ 50%면 요청 수 문구 표시 |

## 3. 시나리오 변수

| 변수 | 단위 | 가정값 | 민감도 범위 | 쓰는 실험 |
|---|---|---|---|---|
| `spot_discount` | 비율 | 0.59(Advisor, t3.medium) — 046의 0.60 대체 후보 | 0.40 / 0.675(현재 가격) / 0.70 | 051, 046 |
| `spot_price_usd_hour` | USD | t3.medium 0.0169 | t3a 0.0179 / t4g 0.0188 | 051 |
| `spot_interruption_upper_per_month` | 비율 | 0.05(t3.medium, <5% 구간) | 0.11(t3a) / 0.22(t4g) | 051 |
| `spot_rerun_hours_per_interruption` | 시간 | 1 | 0 / 4 | 051 |
| `test_days` × `test_hours_per_day` / `demo_days` × `demo_hours_per_day` | 일 × 시간 | 16 × 10 / 8 × 24 | — | 051 |
| `requests_per_weekday` | 건/일 | 20 | 0 / 5 / 100 / 1,000 | 052 |
| `weekend_requests` | 건/일 | 0 | — | 052 |
| `request_fail_rate` | 비율 | 0.02 | 0 / 0.10 | 052 |
| `variable_infra_per_request` | USD | 0.028148(046 보통) | 0.0230 / 0.0224 | 052 |
| `fixed_infra_month` | USD/730시간 | 448.15(046) | 231.56(실제 프로젝트 추정 236 USD/31일) | 052 |
| `llm_per_request` | USD | 0.188208(공용 모형 3턴) | 0.34 / 0.71(실제 프로젝트 추정) | 052 |
| `ebs_headroom` | 배 | 1.2 | 1.0 / 1.5 | 053 |
| `ebs_saving_min_share` | 비율 | 0.10 | 0.05 | 053 |

## 4. 배포 후 실측으로 바꿔 넣을 값

| 가정값 | 실측 출처 | 필요한 필드 |
|---|---|---|
| Spot 가격·할인율(AZ별, 90일) | `aws ec2 describe-spot-price-history`(읽기 전용, `ec2:DescribeSpotPriceHistory` 권한 필요) | 유형, AZ, 시각, 가격 |
| Spot 실제 청구 금액 | Cost Explorer(`UsageType` = `APN2-SpotUsage:t3.medium` 등) | 일자, 사용 유형, 시간, 금액 |
| 회수 횟수·예고 | EC2 Spot 중단 이벤트(EventBridge), 노드 종료 처리기 로그 | 시각, 인스턴스, 유형, AZ |
| 회수 뒤 복구 시간 | 이미지 재다운로드 포함 실제 노드 교체 시간 | 노드 생성·Ready 시각, 파드 Ready 시각 |
| 노드 객체가 지워지는 시점 | EKS 노드 이벤트, 클라우드 컨트롤러 로그 | 인스턴스 종료 시각, 노드 NotReady·삭제 시각 (055에서 관리형 노드 그룹은 측정함. 실제 프로젝트가 다른 노드 관리 방식이면 필요) |
| 이미지 크기·받기 시간 | ECR 이미지 정보, kubelet 이벤트 | 압축 크기, `Successfully pulled image ... in` 시간 |
| 일·기간 인프라 비용, 고정·변동 구분 | Cost Explorer 태그별 일 비용 | 비용 배분 태그(`project`, `env`), 서비스, 사용 유형, 금액 |
| 성공·실패 요청 수 | Phoenix trace(요청 단위로 묶은 span) | `request_id`/`turn_id`, 상태, 시각 |
| 요청당 LLM 비용·토큰 | Phoenix LLM span | 모델 ID, 입력·출력·캐시 토큰 |
| EBS 사용 기록 | CloudWatch `VolumeReadOps`·`VolumeWriteOps`·`VolumeReadBytes`·`VolumeWriteBytes`(14일 이상) | 볼륨 ID, 기간 최대 IOPS·MiB/s |
| EBS 유형·크기 | `describe-volumes` 또는 Terraform plan | `type`, `size_gib`, `iops`, `throughput_mibps` |

## 5. 가설별 결과

| 실험 | H1 | H2 | H3 |
|---|---|---|---|
| 051 | 기각 — Advisor 절감률 t3.medium 59%(< 60%). 현재 가격 기준은 67.5%(공개 자료) | 기각 — drain 실패 0·1건, 예고 없는 회수 실패 구간 47·55초(> 30초) | 지지 — 체크포인트 작업 4회 모두 마지막 체크포인트부터, 없는 작업은 0부터 |
| 052 | 기각 — 방식 A 변동계수 평일 5건 64.0%, 20건 20.4%(< 25%) | 기각 — 고정비 몫 = LLM 비용이 되는 요청 수 105.5건/평일(> 100) | 지지 — 방식 C 변동비 변동계수 0.09~1.3% |
| 054 | 지지 — 웹 대체 파드 300초 345~350초, 30초 74~82초 | 기각(사전 지표) — 마지막 실패 평균 차이 23.5초. 주된 실패 구간 끝은 3.3초 차이(사후) | 기각 — 이미지 없을 때 python-slim +7.2~7.8초(< 10), busybox +3.3~3.7초 |
| 055 | 지지 — (X) 노드 객체 28.5~36.1초에 삭제 | 지지 — (F) 요청 실패 0 / 0 / 0.13% | 지지 — (X) 허용 시간 300초인데 웹 2개 Ready 4.5~4.9초 |
| 053 | 기각 — IOPS는 덮지만 처리량(128·250 MiB/s)은 기본 125로 못 덮음 | 기각 — 8 GiB 5.0%, 5,000 GiB 7.0%(< 10%) | 지지 — InfraFit `ebs_monthly()`와 금액 차이 0(10건) |

## 6. 한계

- 051의 가격은 공개 자료(현재 가격 한 시점 + Advisor 절감률)다. 90일 이력·AZ별 가격은 권한이 없어 **미실행**이다. Advisor 절감률의 산정 기간은 확인하지 못해 근사치로 다룬다.
- 051·054의 회수 영향은 로컬 minikube(노트북 1대, Docker Desktop) 실측이다. 2분 회수 예고, 새 노드의 이미지 재다운로드, 노드 그룹이 새 인스턴스를 띄우는 시간은 055에서 서울 EKS로 쟀다(관리형 노드 그룹, t4g.medium, 각 3회). 실제 회수 빈도와 동시 다발 회수는 여전히 재지 않았다.
- 052는 합성 요청 수(포아송, 주말 0건)와 046의 가정 고정비로 계산했다. 실제 요청 분포·청구와 대조하지 않았다.
- 053은 합성 볼륨이다. 성능 맞춤은 최대치 기준이라 보수적이고, 지연 시간·전환 중 성능은 다루지 않았다.
- 051~054는 AWS 자원을 만들거나 바꾸지 않았다(AWS 호출은 로그인 확인과 거부된 Spot 가격 조회 1회). 055는 사용자 허락을 받아 서울에 EKS 클러스터를 약 0.9시간 만들고 지웠다(추정 약 0.5 USD, 남은 자원 0개 확인).
