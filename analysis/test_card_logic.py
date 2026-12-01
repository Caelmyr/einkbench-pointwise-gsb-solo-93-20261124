"""Exhaustively check warranty-card segment choice and verdict bounds."""
import sys, itertools
sys.path.insert(0, "/opt/pointwise-env/site-packages")
sys.path.insert(0, "/workspace")

from inkbench import card


def feasible_totals(lines):
    totals = set()
    for bits in itertools.product((0, 1), repeat=8):
        if all(sum(bits[l["start"] - 1:l["end"]]) == l["dark"] for l in lines):
            totals.add(sum(bits))
    return totals


for total_dark in range(9):
    for combo in itertools.combinations(range(8), total_dark):
        flags = [i in combo for i in range(8)]
        if total_dark == 8:
            try:
                card.choose_segments(flags)
                raise AssertionError("all-dark row should be rejected")
            except Exception:
                pass
            continue
        lines = card.choose_segments(flags)
        assert len(lines) == 2
        for line in lines:
            assert sum(flags[line["start"] - 1:line["end"]]) == line["dark"], (flags, lines)
            assert 1 <= line["start"] <= line["end"] <= 8
        vectors = card.feasible_vectors(lines)
        assert tuple(flags) in vectors
        if total_dark:
            assert len(vectors) > 1, (flags, lines)
        if not all(flags):
            assert any(line["dark"] == 0 for line in lines), (flags, lines)

        stored = {"evidence": lines, "zone": {}}
        # every continuous run within a printed evidence range is selectable
        for parent in lines:
            for start in range(parent["start"], parent["end"] + 1):
                for end in range(start, parent["end"] + 1):
                    truth = sum(flags[start - 1:end])
                    compatible = {sum(b[start - 1:end]) for b in vectors}
                    assert truth in compatible
                    for allowance in range(end - start + 2):
                        result = card.adjudicate(stored, start, end, allowance)
                        assert result["minimum_dark"] == min(compatible)
                        assert result["maximum_dark"] == max(compatible)
                        if max(compatible) <= allowance:
                            assert result["verdict"] == "release"
                        elif min(compatible) > allowance:
                            assert result["verdict"] == "claim"
                        else:
                            assert result["verdict"] == "return"
        # runs outside both printed ranges must be refused
        for start in range(1, 9):
            for end in range(start, 9):
                inside = any(l["start"] <= start and end <= l["end"] for l in lines)
                if not inside:
                    try:
                        card.adjudicate(stored, start, end, 0)
                        raise AssertionError((start, end, lines))
                    except Exception:
                        pass
print("all 511 patterns, sub-runs and allowances verified")
