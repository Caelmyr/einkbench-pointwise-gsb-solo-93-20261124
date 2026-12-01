import sys, itertools
sys.path.insert(0, "/opt/pointwise-env/site-packages")
sys.path.insert(0, "/workspace")
from inkbench import card
fails = []
for total_dark in range(1, 9):
    for combo in itertools.combinations(range(8), total_dark):
        flags = tuple(i in combo for i in range(8))
        try:
            card.choose_segments(list(flags))
        except Exception:
            fails.append(flags)
print(len(fails))
for f in fails[:20]: print(f)
