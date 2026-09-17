# -*- coding: utf-8 -*-
import io
s = io.open(r"tools.py", encoding="utf-8").read()
old = ('''        out["note"] = (f"{channel}에서 주문하신 외부 채널 건입니다. 배송 조회는 "
                       f"{channel} 고객센터로 문의해야 합니다.")''')
new = ('''        out["note"] = (f"{channel}에서 주문하신 **외부 채널 건으로 우리 응대 범위 밖**입니다. "
                       f"조회·답변은 불가하며 {channel} 고객센터로 **이첩** 안내합니다.")''')
if old in s:
    io.open(r"tools.py", "w", encoding="utf-8", newline="\n").write(s.replace(old, new))
    print("REPLACED")
else:
    print("OLD NOT FOUND; current block:")
    i = s.find('if out.get("is_external_channel"):')
    print(repr(s[i:i+240]))
