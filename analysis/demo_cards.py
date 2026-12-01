import sys, math
sys.path.insert(0, "/opt/pointwise-env/site-packages")
sys.path.insert(0, "/workspace")
from inkbench import demo, card
import numpy as np

white, captures, zones = demo.generate()
ref = np.array(white.convert("L"), dtype=np.int16)
limit = 8
for cap, fname, meta in captures:
    shot = np.array(cap.convert("L"), dtype=np.int16)
    delta = ref - shot
    for z in zones:
        x, y = z["origin"]; w, h = z["width"], z["height"]
        row = math.floor(y + h / 2)
        xs = [math.floor(x + k * (w - 1) / 7) for k in range(8)]
        flags = [bool(delta[row, cx] >= limit) for cx in xs]
        lines = card.choose_segments(flags)
        bits = "".join("1" if f else "0" for f in flags)
        print(f"{fname:12s} {z['name']:12s} {bits} -> {lines}")
