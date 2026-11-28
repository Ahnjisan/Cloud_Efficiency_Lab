# Amazon EKS — 클러스터 비용과 Pod 배분

[AWS 서비스 목차](../README.md) · [로컬 Kubernetes 실험](../../../experiments/015-kubernetes-rollback/README.md)

EKS는 Kubernetes 제어면을 제공한다. [Kubernetes 자원 관리](../../platforms/kubernetes/resource-management.md)에서 요청을 낮추는 결정과 청구 절감이 연결되는 조건을 살펴본다.

## 전체 비용의 범위

클러스터 요금은 Kubernetes 버전 지원 단계 등 조건에 따른다. Worker EC2 또는 Fargate, EBS·EFS, 로드 밸런서, NAT·전송, 관측과 기타 사용 기능을 분리해 기록한다. 장애 대응·배치 제약으로 필요한 빈 공간과 실제 제거할 수 있는 유휴 노드를 구분한다.

## 가상 배분

한 달에 제어면 $70, 노드 $240, 저장·LB·전송·관측 $90이면 $400이다. 두 팀에 노드의 $180을 2:1로 배분하고 노드 유휴 $60을 별도 표시하면 팀 비용 $120·$60, 유휴 $60, 그 외 $160이다. 팀 A 요청을 낮춰 배분액이 내려가도 노드가 그대로면 $400은 변하지 않는다.

AWS Split Cost Allocation Data는 지원 환경에서 노드 컴퓨팅 비용을 컨테이너 수준으로 나눌 근거를 제공한다. vCPU·메모리의 `SplitUsage`는 예약량과 실제 사용량 중 큰 값이다. [Kubernetes 관측과 비용](../../platforms/kubernetes/observability-and-cost.md#가상-배분)에서 OpenCost의 자원 할당 비용 기준과 비교한다. 기존 노드 행에 분할 행을 더해 합계를 중복 계산하지 않는다. OpenCost는 구성한 가격과 배분 정책에 따른 관점을 제공하며 실제 청구 범위는 [AWS 비용 데이터](../cost-data/README.md)로 대사한다.

## 이해도 확인

Pod 요청을 줄인 뒤 청구 감소를 판단하려면 노드 수 외에 어떤 항목을 확인하는가?

## 근거와 확인 범위

- [Amazon EKS Pricing — Cluster pricing 및 관련 비용](https://aws.amazon.com/eks/pricing/) · 2026-11-08 확인
- [AWS Data Exports · Understanding split cost allocation data](https://docs.aws.amazon.com/cur/latest/userguide/split-cost-allocation-data.html) · 2026-11-08 확인
- [AWS Data Exports — Split line item details](https://docs.aws.amazon.com/cur/latest/userguide/split-line-item-columns.html)

이 문서의 예시는 설명용 가정이다. 실제 환경의 결과와 적용 가능성은 별도로 확인한다.

## 추가(2026-11-15) — 표준·연장 지원 클러스터 요금, maxPods, 시스템 Pod 몫

> EKS에서 Pod의 CPU 요청을 줄였는데 노드 수가 줄지 않는 경우는 언제인가?

**과금 단위**(서울, [2026-11-15 사본](../../../references/aws-price-list-apn2-2026-11-15.json), AmazonEKS 게시일 2026-11-11, EC2 게시일 2026-11-14):

| 항목 | 요율 | 월(730시간) |
|---|---:|---:|
| 클러스터 — 표준 지원 버전 | 0.10 USD/시간 | 73.00 USD |
| 클러스터 — 연장 지원 버전 | 0.60 USD/시간 (표준 0.10 + 연장 0.50) | 438.00 USD |
| 노드 m7g.large (EC2 Linux 온디맨드) | 0.1003 USD/시간 | 73.22 USD/대 |

버전 업그레이드를 미루면 클러스터 요금이 6배가 됩니다. 노드 수와 무관한 **상시 고정비**입니다.

**maxPods.** VPC CNI 기본 설정에서 노드당 Pod 수 상한은 `ENI 수 × (ENI당 IP − 1) + 2`입니다. 관리형 노드 그룹은 vCPU 30 미만이면 110, 이상이면 250이 추가 상한입니다. EKS Auto Mode는 `min(110, ENI × (IP − 1))`입니다. m7g.large는 ENI 3개, ENI당 IP 10개라 **29개**입니다.

**가상 예시 — 슬롯이 먼저 찬다.** m7g.large(2 vCPU) 2대, 노드마다 DaemonSet Pod 3개(네트워크·프록시·에이전트, 가정), 클러스터 전체 CoreDNS 2개(가정). 시스템 Pod가 슬롯 58개 중 8개를 쓰므로 앱 Pod는 50개까지입니다. 앱 Pod가 0.05 vCPU씩 요청하면 CPU로는 70개 넘게 들어가지만 **슬롯이 먼저 바닥나** 51번째 Pod부터 세 번째 노드가 필요합니다(노드 비용 146.44 → 219.66 USD/월). 이때 요청을 0.05에서 0.03 vCPU로 줄여도 노드 수는 그대로입니다. "요청 감소 → 비용 감소"는 CPU·메모리가 병목일 때만 성립하며, [실험 031](../../../experiments/031-container-runtime-cost/README.md)에서 실행 방식별로 비교합니다.

**낭비 판단 자료.** 클러스터 Kubernetes 버전과 지원 단계, 노드별 Pod 수와 maxPods, 시스템 Pod 수, 노드별 요청 합계 대 할당 가능량. 접두사 위임(prefix delegation) 사용 여부에 따라 maxPods가 달라지므로 CNI 설정을 모르면 **판단 보류**입니다.

**확인 문제.** ENI 4개, ENI당 IP 15개인 노드의 maxPods는? **해설.** 4 × 14 + 2 = 58입니다(관리형 노드 그룹 상한 110보다 작으므로 58).

| 공식 자료 (확인일 2026-11-15) | 확인 범위 |
|---|---|
| [Amazon EKS pricing](https://aws.amazon.com/eks/pricing/) | 표준 0.10, 연장 지원 합계 0.60 USD/시간 |
| [Amazon EKS — maximum Pods per node](https://docs.aws.amazon.com/eks/latest/userguide/choosing-instance-type.html) | maxPods 식, 관리형 노드 그룹 상한 110/250, Auto Mode 식 |
| [Amazon EC2 instance types — general purpose network specifications](https://docs.aws.amazon.com/ec2/latest/instancetypes/gp.html) | m5.large·m7g.large·m7i.large ENI 3개, IP 10개 |

## 추가(2026-11-28) — 클러스터 고정비의 범위, Spot 중단, 0대까지 줄이기, 클러스터 분리

> 작은 서비스 하나를 EKS에 올리면 요청이 한 건도 없을 때 한 달에 얼마가 나오는가?

**요청과 무관하게 나가는 것**(서울, [2026-11-15 사본](../../../references/aws-price-list-apn2-2026-11-15.json), 730시간):

| 항목 | 월 USD | 줄일 수 있는가 |
|---|---:|---|
| EKS 클러스터(표준 지원) | 73.00 | 삭제 외에는 없음. 클러스터를 나누면 개수만큼 늘어남 |
| 관리형 노드 그룹 m7g.large 1대 | 73.22 | 노드 그룹 자체는 추가 요금 없음(EC2 요금만). 대수·유형·Spot으로 조정 |
| NAT 게이트웨이 1개 + 공인 IPv4 | 46.72 | AZ 수만큼 늘어남([VPC 노트](../vpc/README.md)) |
| 인터페이스 엔드포인트 1개 · 1 AZ | 9.49 | 엔드포인트 × AZ마다 |

**관리형 노드 그룹과 Spot.** 관리형 노드 그룹은 EC2 인스턴스 요금만 냅니다. Spot 용량 유형을 쓰면 온디맨드보다 싸지만 가격이 AZ·시간에 따라 바뀌고, 회수될 때 **2분 전 알림** 뒤 인스턴스가 종료됩니다. 비용 계산에 넣을 것은 할인율만이 아닙니다: 회수 때 다시 뜨는 Pod의 이미지 풀(네트워크 처리 요금), 처리 중이던 작업의 재실행, 최소한 남겨 둘 온디맨드 대수.

**0대까지 줄이기.** KEDA는 큐 길이 같은 지표로 Deployment를 0개까지 줄입니다(`minReplicaCount` 기본 0, `cooldownPeriod` 기본 300초). Pod가 0이 돼도 **노드가 남아 있으면 요금은 그대로**입니다. 절감은 그 워커 전용 노드(또는 Fargate)가 함께 사라질 때만 생깁니다([실험 039](../../../experiments/039-worker-scale-to-zero/README.md): 공유 노드면 절감 0, Fargate면 81~94%). 대가는 꺼진 상태에서 도착한 첫 작업의 대기 시간입니다.

**단일 클러스터와 분리.** 환경(개발·운영)이나 팀별로 클러스터를 나누면 클러스터 요금 73 USD와 시스템 Pod(CoreDNS·CNI·프록시·관측 에이전트)를 위한 노드 여유가 클러스터마다 붙습니다. 하나로 합치면 고정비는 줄지만 장애·권한·업그레이드의 영향 범위가 커집니다. 이것은 비용만으로 정할 수 없는 선택이며, 격리 요구를 모르면 **판단 보류**입니다.

**가상 예시.** 노드 3대(m7g.large), NAT 1개, 1 AZ: 73.00 + 219.66 + 46.72 = 339.38 USD/월. 노드 2대를 Spot(할인 60% 가정)으로 바꾸면 219.66 → 131.79 USD로 87.86 USD 줍니다. 개발 클러스터를 하나 더 만들면(노드 1대, NAT 공유 불가 가정) 73.00 + 73.22 + 46.72 = 192.94 USD가 더 붙습니다. [실험 046](../../../experiments/046-eks-network-fixed-cost/README.md)에서 AZ·엔드포인트 조합별로 계산했습니다.

**낭비 판단 자료.** 클러스터 수와 용도, 노드 그룹별 용량 유형·대수·사용률, Spot 회수 횟수, KEDA 대상 워크로드가 전용 노드인지, 꺼진 시간 비율과 첫 작업 대기 요구.

**확인 문제.** 워커 Pod를 KEDA로 하루 20시간 0개로 줄였는데 청구액이 그대로입니다. 무엇을 확인해야 하나요? **해설.** 그 Pod가 쓰던 노드가 다른 Pod와 함께 쓰는 공유 노드인지 확인합니다. 노드 수가 줄지 않았다면 요금은 줄지 않습니다. 전용 노드 그룹의 최소 크기가 0인지, Cluster Autoscaler·Karpenter가 빈 노드를 회수하는지도 봅니다.

| 공식 자료 (확인일 2026-11-28) | 확인 범위 |
|---|---|
| [Amazon EKS pricing](https://aws.amazon.com/eks/pricing/) | 클러스터 시간 요금, 노드는 EC2 요금(2026-11-15 확인 내용 재사용) |
| [Spot Instance interruptions](https://docs.aws.amazon.com/AWSEC2/latest/UserGuide/spot-interruptions.html) | 회수 2분 전 알림 |
| [KEDA — ScaledObject specification](https://keda.sh/docs/latest/reference/scaledobject-spec/) | `minReplicaCount` 기본 0, `cooldownPeriod` 기본 300초, `pollingInterval` 기본 30초([실험 039](../../../experiments/039-worker-scale-to-zero/README.md)에서 2026-11-27 확인) |
