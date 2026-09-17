# -*- coding: utf-8 -*-
"""여러 모듈이 함께 쓰는 잡동사니."""
from concurrent.futures import ThreadPoolExecutor

from langchain_core.rate_limiters import InMemoryRateLimiter

from config import WORKERS

# 무료 티어(Gemini) 분당 15회 한도를 지키기 위해 라우터·답변·채점기가 **하나의 리미터**를 공유한다.
# 리미터는 인스턴스 단위로 스레드 간 요청을 직렬화하므로, chain 마다 따로 만들면 총 횟수가
# 모델 한도(15/RPM)를 초과한다.
RATE_LIMITER = InMemoryRateLimiter(requests_per_second=0.1)   # 분당 6회 — 15/RPM에 여유


def pmap(fn, items, workers=WORKERS):
    """여러 건을 동시에 호출한다. 결과 순서는 입력 순서와 같다.

    LLM 호출은 대부분 응답을 기다리는 시간이라 동시에 보내면 거의 그 배수만큼 빨라진다.
    실제 호출 빈도는 RATE_LIMITER 가 분당 한도로 직렬화한다.
    """
    with ThreadPoolExecutor(max_workers=workers) as ex:
        return list(ex.map(fn, items))


def show_graph(compiled):
    """그래프 구조를 mermaid 로 출력한다."""
    print(compiled.get_graph().draw_mermaid())