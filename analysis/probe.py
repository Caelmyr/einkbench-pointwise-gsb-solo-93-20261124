import sys, math
sys.path.insert(0, "/opt/pointwise-env/site-packages")
sys.path.insert(0, "/workspace")
from inkbench import demo
import numpy as np

white, captures, zones = demo.generate()
ref = np.array(white.convert("L"), dtype=np.int16)
limit = 8  # default report threshold

print("zones:", zones)
for cap, fname, meta in captures:
    shot = np.array(cap.convert("L"), dtype=np.int16)
    delta = ref - shot
    print("\n====", fname, meta)
    for z in zones:
        x, y = z["origin"]; w, h = z["width"], z["height"]
        row = y + h // 2
        xs = [math.floor(x + k * (w - 1) / 7) for k in range(8)]
        vals = [int(delta[row, cx]) for cx in xs]
        dark = [v >= limit for v in vals]
        print(f"{z['name']:12s} row={row} xs={xs}")
        print(f"  residuals={vals}")
        print(f"  dark={['1' if d else '0' for d in dark]} count={sum(dark)}")
