# -*- coding: utf-8 -*-
import io
p = io.open("prompts.py", encoding="utf-8").read()

def dump_block(start_marker, end_marker, width=600):
    i = p.find(start_marker)
    j = p.find(end_marker, i + 1)
    print(f"##### {start_marker} --> {end_marker} [len {j-i}]")
    print(p[i:j])

# 1) INTERNAL 카테고리 정의
dump_block("- INTERNAL :", "\n[분류 원칙]", 400)

# 2) INTERNAL 라우트 의무 도구 (ANSWER_RULES 내)
dump_block("- INTERNAL  :", "\n- 공통", 700)

# 3) MALL 외부채널 규칙 여부
i = p.find("[라우트별 의무 도구]")
print("##### [라우트별 의무 도구] 전체")
print(p[i:i+1500])
