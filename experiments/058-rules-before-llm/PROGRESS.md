# 진행 기록

"이어서 진행해"라고 하면 끝나지 않은 첫 줄부터 한다. 057은 다른 세션이 맡는다.

- [x] 규칙 파일 해시 확인, worktree 생성(`exp/058-rules-before-llm`)
- [x] 실행 전 결정과 수집 규칙
- [x] 자료 수집 → `candidates.csv`, `values.csv`
- [x] 정답 → `gold.csv`, human-review 120개
- [x] 프롬프트(기존 1,029개로만 다듬기), 채점·분석 코드 고정
- [x] 본 실행 A·B·D 각 3번, 채점, 숫자 대조
- [x] 3단계 운영 시험(`ops.py`)
- [x] 보고서, 숫자 대조
- [x] 컨테이너 정리(`lab058-pg`만 삭제)
- [x] 사용자가 `human-review/정답확인_120개.csv`를 채우면: 일치율 계산 → 95% 미만이면 정답을 고치고 `analyze.py`, `posthoc.py`, `verify.py`만 다시 실행 → 수정 전후를 README에 모두 남김 → `after-review/불일치_이름가림.csv` 전달
- [ ] (선택) 사용자가 `after-review/불일치_이름가림.csv`를 보고 정답을 더 고치면 `corrections.csv`에 넣고 `rescore.py` 실행
- [ ] push 여부는 사용자가 정한다
