import sys, math
sys.path.insert(0, "/opt/pointwise-env/site-packages")
sys.path.insert(0, "/workspace")
from inkbench.card import sample_line

# exactly 8 px wide: first/last included, seven equal gaps of (w-1)/7 = 1
row, cols = sample_line({"origin": [10, 20], "width": 8, "height": 5})
assert row == 22 and cols == [10, 11, 12, 13, 14, 15, 16, 17], (row, cols)

# fractional positions: width 15 -> gaps of 14/7 = 2 exactly
row, cols = sample_line({"origin": [0, 0], "width": 15, "height": 3})
assert cols == [0, 2, 4, 6, 8, 10, 12, 14], cols

# width 10 -> gaps 9/7 = 1.285..., floors expected
row, cols = sample_line({"origin": [5, 7], "width": 10, "height": 4})
expected = [math.floor(5 + k * 9 / 7) for k in range(8)]
assert row == 9 and cols == expected and cols[0] == 5 and cols[-1] == 14, (row, cols, expected)
print("sampling ok:", cols)
