# 진행 기록

"이어서 진행해"라고 하면 끝나지 않은 첫 줄부터 한다. 057은 다른 세션이 맡는다.

- [x] 규칙 파일 해시 확인, worktree 생성(`exp/058-rules-before-llm`)
- [x] 실행 전 결정과 수집 규칙
- [x] 자료 수집 → `candidates.csv`, `values.csv`
- [x] 정답 → `gold.csv`, human-review 120개
- [x] 프롬프트(기존 1,029개로만 다듬기), 채점·분석 코드 고정
- [x] 본 실행 A·B·D 각 3번, 채점, 숫자 대조
- [ ] 3단계 운영 시험 (`ops.py up`, `ops.py test 이름`, `ops.py down`. 057의 저장소 측정이 끝난 뒤 시작. 결과를 README의 @@OPS@@ 자리에 적는다)
- [ ] 보고서, 숫자 대조
- [ ] 컨테이너 정리
