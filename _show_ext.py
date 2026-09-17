# -*- coding: utf-8 -*-
import io

s = io.open("tools.py", encoding="utf-8").read()
i = s.find('if out.get("is_external_channel"):')
j = s.find("\n\n", i)
seg = s[i:j]
print(repr(seg))
