"""Optional load fixture. python generate.py 1000000 new.csv"""

import sys
from pathlib import Path

count = int(sys.argv[1])
if not 1 <= count <= 2000000:
    raise ValueError("Use 1 to 2000000")
with Path(sys.argv[2]).open("x", encoding="utf8") as out:
    out.write("id,x,y\n")
    for i in range(count):
        out.write(f"{i + 1:08d},{30 + i % 1000 / 1000},{20 + i // 1000 / 1000}\n")
