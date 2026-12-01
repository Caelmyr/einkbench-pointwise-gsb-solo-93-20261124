#!/usr/bin/env python3
"""Self-check the refresh planner and select the GSB-93 fixture table.

This is a development/verification script (not part of the controller).
It cross-checks the exhaustive simulator against a hand-written loop and
searches a deterministic integer increment table whose optimal legal
script guarantees both zones with exactly two clears.
"""
import random
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
sys.path.insert(0, "/opt/pointwise-env/site-packages")

from inkbench import refresh_plan as rp  # noqa: E402


def hand_simulate(inc, clears):
    r = [0.0] * len(inc[0])
    out = []
    clear_at = {g: z for g, z in clears}
    for f, row in enumerate(inc):
        for z, v in enumerate(row):
            r[z] += v
        out.append(tuple(r))
        gap = f + 1
        if gap in clear_at:
            r[clear_at[gap]] = 0.0
    return out


def main():
    scheds = rp.enumerate_schedules()
    assert len(scheds) == 35, len(scheds)
    # legal constraints: no adjacent gaps, <=2 clears, one zone per gap
    for s in scheds:
        gaps = [c.gap for c in s]
        assert len(gaps) == len(set(gaps))
        assert all(b - a != 1 for a, b in zip(gaps, gaps[1:]))
        assert len(s) <= 2

    table = [
        [2, -2],   # frame 1 (cycle starts at zero -> d1 must be within limit)
        [3, 4],    # frame 2
        [-5, -3],  # frame 3
        [4, 5],    # frame 4
        [-3, -4],  # frame 5
        [2, 3],    # frame 6
    ]
    # Cross-check every schedule against the independent implementation.
    for s in scheds:
        got = rp.simulate(table, s)
        want = hand_simulate(table, [(c.gap, c.zone) for c in s])
        assert got == [list(row) for row in want], (s, got, want)
    print("cross-check OK over", len(scheds), "schedules")

    plan = rp.solve(table, limit_dn=3.0)
    print("candidate count:", plan["candidate_count"])
    print("baseline guaranteed:", plan["baseline_no_clear"]["guaranteed_zone_ids"])
    for cand in plan["candidates_ranked"][:6]:
        print("rank cand:",
              [(r["gap"], r["clear_zone_id"]) for r in cand["schedule"]],
              "guaranteed=", cand["guaranteed_zone_ids"],
              "clears=", cand["clears"], "viol=", cand["violation_checkpoints"],
              "matrix=", cand["per_frame_residual_dn"])
    print("adopted:", [(r["gap"], r["clear_zone_id"]) for r in plan["adopted"]["schedule"]],
          plan["adopted"]["guaranteed_zone_ids"])

    # Deterministic search for a clean both-guaranteed / exactly-2-clear case
    # with no 1-clear both solution and a unique adopted schedule.
    rng = random.Random(9318)
    chosen = None
    for _ in range(300000):
        t = []
        for f in range(6):
            if f == 0:
                row = [rng.randint(-3, 3), rng.randint(-3, 3)]
            else:
                row = [rng.randint(-6, 6), rng.randint(-6, 6)]
            t.append(row)
        p = rp.solve(t, limit_dn=3.0)
        a = p["adopted"]
        both2 = [c for c in p["candidates_ranked"]
                 if len(c["guaranteed_zone_ids"]) == 2 and c["clears"] == 2]
        both_leq1 = [c for c in p["candidates_ranked"]
                     if len(c["guaranteed_zone_ids"]) == 2 and c["clears"] <= 1]
        if (p["all_zones_guaranteed"] and a["clears"] == 2
                and not both_leq1 and len(both2) == 1):
            chosen = (t, a["schedule"])
            break
    if chosen:
        print("CHOSEN_TABLE =", chosen[0])
        print("CHOSEN_SCHEDULE =", [(r["gap"], r["clear_zone_id"]) for r in chosen[1]])
    else:
        print("no unique fixture table found; using hand table above")


if __name__ == "__main__":
    main()
