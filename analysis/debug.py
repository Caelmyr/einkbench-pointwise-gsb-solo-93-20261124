import sys, itertools
sys.path.insert(0, "/opt/pointwise-env/site-packages")
sys.path.insert(0, "/workspace")
from inkbench import card
for total_dark in range(1, 9):
    for combo in itertools.combinations(range(8), total_dark):
        flags = [i in combo for i in range(8)]
        try:
            lines = card.choose_segments(flags)
        except Exception as e:
            print("RAISE", flags, e); continue
        for line in lines:
            if not (1 <= line["start"] <= line["end"] <= 8):
                print("BAD", flags, lines)
                break
