# -*- coding: utf-8 -*-
import io

s = io.open("tools.py", encoding="utf-8").read()
old = ('out["note"] = (f"{channel}에서 주문하신 외부 채널 건입니다. 배송 조회는 "\n'
       '                       f"{channel} 고객센터로 문의해야 합니다.")')
new = ('out["note"] = (f"{channel}에서 주문하신 외부 채널 건입니다. 우리 응대 범위 밖이며 "\n'
       '                       f"이첩 대상입니다. {channel} 고객센터로 이첩 안내해 드립니다.")')
if old in s:
    s = s.replace(old, new)
    io.open("tools.py", "w", encoding="utf-8").write(s)
    print("REPLACED")
else:
    print("NOT_FOUND")
    i = s.find('out["note"] = (f"{channel}에서 주문하신')
    print(repr(s[i:i+230]))
