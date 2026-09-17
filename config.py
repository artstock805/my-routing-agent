# -*- coding: utf-8 -*-
"""한곳에 모아 둔 설정. 여기 값만 바꿔도 동작이 달라진다.

- MODEL        : 라우팅용(분류). 호출이 많고 출력이 짧아 가벼운 등급이면 충분하다.
- ANSWER_MODEL : 근거 조회·답변 생성용. 라우트별 근거가 붙어 지켜야 할 조건이 많다.
- CONF_THRESHOLD: 라우팅 확신도가 이 값 미만이면 사람(상담원)에게 이관한다.
"""
import os
from pathlib import Path

BASE = Path(__file__).parent
DOCS = BASE / "docs"
DATA = BASE / "data"


def _load_dotenv():
    p = BASE / ".env"
    if p.exists():
        for line in p.read_text(encoding="utf-8-sig").splitlines():
            line = line.strip()
            if line and not line.startswith("#") and "=" in line:
                k, v = line.split("=", 1)
                cur = os.environ.get(k.strip())
                if not cur:                       # 빈 값(환경에 미리 선언된 경우)도 .env 값으로 채운다
                    os.environ[k.strip()] = v.strip()


_load_dotenv()

MODEL = os.environ.get("MODU_MODEL", "gpt-5.6-luna")
ANSWER_MODEL = os.environ.get("MODU_ANSWER_MODEL", "gpt-5.6-terra")
GRADER_MODEL = ANSWER_MODEL            # 답변 적절성 채점용. 평가 결과와 별개로 모델을 바꿔 재검증 가능

CONF_THRESHOLD = 0.5                   # 분류 확신도 임계값 — 미만이면 이관
MAX_TOOL_TURNS = 3                     # 도구 호출 루프 상한
GUARDRAIL_RETRY = 1                    # 가드레일 위반 시 재생성 횟수
WORKERS = int(os.environ.get("MODU_WORKERS", "4"))

CATEGORIES = ["MALL", "FINANCE", "INTERNAL", "OTHER"]