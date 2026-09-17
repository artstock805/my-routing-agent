# my-routing-agent — 라우팅 에이전트

기업 공통 응대 에이전트 — **쇼핑몰(MALL)·금융(FINANCE)·사내(INTERNAL)·범위 밖(OTHER)**
4개 카테고리로 문의를 라우팅하고, 카테고리별 의무 도구 호출 + 조회 근거만으로 답변합니다.

## 구조

```
app.py            LangGraph 정의 — route → answer → guard
data/             goldenset.json(평가셋 16건) · results.json(평가 결과)
evaluate.py       평가 실행기 (① 도구 호출 ② 답변 적절성, 직렬/isolated)
prompts.py        라우팅 가이드·답변 규칙 프롬프트
tools.py          도구 목록(주문 조회·금융 상품·사내 안내 단계) + mock 데이터
report/           REPORT.md — 최종 성능 리포트
```

## 빠른 시작

```bash
pip install -r requirements.txt
cp .env.example .env   # GOOGLE_API_KEY 설정

python evaluate.py                 # 전체 평가 (채점기 자기검증 포함)
python evaluate.py --skip-selfcheck
python chat.py "주문번호 O-1003 배송 상태 알려주세요."
```

## 성능 요약

| 지표 | 값 |
| --- | --- |
| ① 도구 호출 적절성 | **100.0%** (16/16) |
| ② 답변 적절성 | **100.0%** (16/16) |
| 카테고리 | **100.0%** (16/16) |

> 평가셋은 **난이도 포함 — 쉬움 2 · 중간 7 · 어려움 7**, 카테고리별 16건 구성.
> 자세한 실험·개선 과정은 → **[report/REPORT.md](report/REPORT.md)** 를 참고하세요.
