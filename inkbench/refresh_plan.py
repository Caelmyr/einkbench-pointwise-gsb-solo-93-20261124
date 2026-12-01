"""Cyclic local-clear planning for the mall e-ink call screen.

The fixed page sequence is written once per cycle (six frames for the
GSB-93 card).  The bench wrote every step separately from a stable white
and photographed it; in EInkBench the signed mean DN residual inside each
pre-drawn white sample zone is that step's increment.  Sign convention is
the EInkBench camera-space residual::

    signed_mean_dn = mean(L(reference) - L(capture))

so a sample that came back darker than settled white is positive (dark
ghost) and a brighter sample is negative (bright ghost), exactly as the
task defines.

During real cyclic writing the surviving residual of a zone accumulates
with the next step's increment and signed values may cancel.  A local clear
scheduled in the gap *after* frame ``k`` (the gap is labelled by the frame
just written, ``gap k``) clears exactly one zone in that one gap and makes
that zone start from zero before frame ``k+1``.

Scheduling rules (from the task):

* six frames per cycle, gaps ``1..5`` only; the post-frame-6 routine is the
  fixed end-of-cycle full-screen white reset with its fixed wait, it zeroes
  both zones and is **not** a movable inter-step gap;
* at most two local clears per cycle;
* one gap hosts at most one clear and that clear touches one zone;
* two consecutive gaps may not both carry a clear (power needs a rest);
* a zone is promised usable on every frame iff every post-write checkpoint
  satisfies ``abs(signed_mean_residual) <= limit_dn`` (3 DN for this card).

The module is deliberately framework-light: measurement reuses the exact
EInkBench luminance/delta math so the planner reads the same numbers the
report CSV shows.
"""

from __future__ import annotations

import csv
import json
from dataclasses import dataclass, field
from itertools import combinations, product
from pathlib import Path
from typing import Any, Iterable, Sequence

import numpy as np
from PIL import Image

SCHEMA = "einkbench.refresh_plan/v1"
CARD_FRAMES = 6
LIMIT_DN = 3.0
MAX_CLEARS_PER_CYCLE = 2

# The two pre-drawn white sample zones, given as inclusive corner pairs in
# original-image pixel coordinates.  EInkBench stores a zone as
# origin + width/height where the two-click interaction stores
# width = |x1-x2| + 1 and height = |y1-y2| + 1 (static/ink.js), and draws
# the outline at (x, y) .. (x+w-1, y+h-1), i.e. exactly the stated corners.
TITLE_ZONE = {
    "id": "title",
    "name": "标题白样区",
    "origin": [12, 15],
    "width": 21,
    "height": 15,
    "corners_inclusive": [[12, 15], [32, 29]],
}
NUMBER_ZONE = {
    "id": "number",
    "name": "号码白样区",
    "origin": [58, 15],
    "width": 21,
    "height": 15,
    "corners_inclusive": [[58, 15], [78, 29]],
}
DEFAULT_ZONES: list[dict[str, Any]] = [TITLE_ZONE, NUMBER_ZONE]

GAP_CSV_COLUMNS = [
    "gap_label_after_frame",
    "frame_just_written",
    "gap_id",
    "clear_zone_id",
    "clear_zone_name",
    "controller_command",
    "effect",
    "following_frame",
]


def normalize_zones(zones: Sequence[dict[str, Any]] | None) -> list[dict[str, Any]]:
    """Ensure every zone carries stable ``id``/``name`` keys."""
    normalized: list[dict[str, Any]] = []
    for index, zone in enumerate(zones or DEFAULT_ZONES):
        zone = dict(zone)
        zone.setdefault("id", f"zone-{index + 1}")
        zone.setdefault("name", f"Zone {index + 1}")
        zone["origin"] = [int(v) for v in zone["origin"]]
        zone["width"] = int(zone["width"])
        zone["height"] = int(zone["height"])
        normalized.append(zone)
    return normalized


# ---------------------------------------------------------------------------
# Measurement (same convention as inkbench.residual)
# ---------------------------------------------------------------------------

def luminance(path: str | Path) -> np.ndarray:
    """Return the 8-bit display-luminance field of a photo (PIL 'L')."""
    with Image.open(path) as photo:
        return np.array(photo.convert("L"), dtype=np.int16)


def zone_crop(values: np.ndarray, zone: dict[str, Any]) -> np.ndarray:
    x, y = zone["origin"]
    w, h = int(zone["width"]), int(zone["height"])
    return values[y:y + h, x:x + w]


def signed_mean_dn(reference_l: np.ndarray, capture_l: np.ndarray,
                   zone: dict[str, Any]) -> float:
    """Signed mean residual in DN: reference minus capture (dark => +)."""
    delta = reference_l.astype(np.int16) - capture_l.astype(np.int16)
    return round(float(np.mean(zone_crop(delta, zone))), 3)


def measure_increments(reference_path: str | Path,
                       capture_paths: Sequence[str | Path],
                       zones: Sequence[dict[str, Any]] = DEFAULT_ZONES,
                       shot_meta: Sequence[dict[str, Any]] | None = None
                       ) -> tuple[list[list[float]], list[dict[str, Any]]]:
    """Measure one signed increment per step per zone from the bench photos.

    ``capture_paths`` must be in fixed page (work-step) order.  Returns
    ``(increments[frame][zone], readings)`` where readings carry the
    per-frame/per-zone values for the archive.
    """
    reference_l = luminance(reference_path)
    increments: list[list[float]] = []
    readings: list[dict[str, Any]] = []
    for index, path in enumerate(capture_paths):
        capture_l = luminance(path)
        if capture_l.shape != reference_l.shape:
            raise ValueError(
                f"Capture {path} size {capture_l.shape} != reference {reference_l.shape}")
        row: list[float] = []
        zone_readings: list[dict[str, Any]] = []
        for z_index, zone in enumerate(zones):
            mean_dn = signed_mean_dn(reference_l, capture_l, zone)
            row.append(mean_dn)
            zone_readings.append({
                "zone_id": zone.get("id", f"zone-{z_index + 1}"),
                "zone_name": zone.get("name", f"Zone {z_index + 1}"),
                "signed_mean_dn": mean_dn,
            })
        increments.append(row)
        meta = dict(shot_meta[index]) if shot_meta and index < len(shot_meta) else {}
        readings.append({
            "step": index + 1,
            "image": str(Path(path).name),
            **meta,
            "zones": zone_readings,
        })
    return increments, readings


def resolve_zones(settings_zones: Sequence[dict[str, Any]] | None
                   ) -> list[dict[str, Any]]:
    """Merge app settings zones with the canonical GSB-93 spec by position."""
    resolved: list[dict[str, Any]] = []
    for index, zone in enumerate(settings_zones or DEFAULT_ZONES):
        base = dict(DEFAULT_ZONES[index]) if index < len(DEFAULT_ZONES) else {}
        resolved.append({**base, **dict(zone or {})})
    return normalize_zones(resolved)


def increments_from_library_record(record: dict[str, Any], library: Any,
                                   zones: Sequence[dict[str, Any]] | None = None
                                   ) -> tuple[list[list[float]], list[dict[str, Any]]]:
    """Measure increments straight from an EInkBench batch/report record.

    Frame append order is the bench work-step / fixed page order.  When the
    record is a saved report snapshot it contains the same ``frames`` and
    ``settings``; the caller may pass the archived zones explicitly.
    """
    norm = resolve_zones(zones if zones is not None
                          else record.get("settings", {}).get("zones"))
    reference_path, _ = library.paths(record, None)
    capture_paths: list[Path] = []
    meta: list[dict[str, Any]] = []
    for shot in record["frames"]:
        _, path = library.paths(record, shot["id"])
        capture_paths.append(path)
        meta.append({
            "capture_id": shot["id"],
            "filename": shot.get("filename"),
            "wait_ms": shot.get("wait"),
            "trial": shot.get("trial"),
            "previous_pattern": shot.get("pattern"),
        })
    return measure_increments(reference_path, capture_paths, norm, meta)


# ---------------------------------------------------------------------------
# Schedule enumeration and cyclic simulation
# ---------------------------------------------------------------------------

@dataclass(frozen=True)
class Clear:
    gap: int          # gap label = frame just written (1..n_frames-1)
    zone: int         # index into zones

    def as_dict(self, zones: Sequence[dict[str, Any]]) -> dict[str, Any]:
        zone = zones[self.zone]
        return {"gap": self.gap, "after_frame": self.gap,
                "clear_zone_id": zone["id"], "clear_zone_name": zone["name"]}


def enumerate_schedules(n_frames: int = CARD_FRAMES,
                        n_zones: int = len(DEFAULT_ZONES),
                        max_clears: int = MAX_CLEARS_PER_CYCLE
                        ) -> list[tuple[Clear, ...]]:
    """Every legal local-clear script for one cycle, including the empty one."""
    gaps = list(range(1, n_frames))  # gap k sits after frame k
    schedules: list[tuple[Clear, ...]] = []
    for size in range(0, min(max_clears, len(gaps)) + 1):
        for chosen_gaps in combinations(gaps, size):
            if any(b - a == 1 for a, b in zip(chosen_gaps, chosen_gaps[1:])):
                continue  # consecutive gaps cannot both clear (power rest)
            for zone_choice in product(range(n_zones), repeat=size):
                schedules.append(tuple(
                    Clear(gap=g, zone=z) for g, z in zip(chosen_gaps, zone_choice)))
    # Deterministic order: fewer clears first, then gap/zone lexicographic.
    schedules.sort(key=lambda s: (len(s), [(c.gap, c.zone) for c in s]))
    return schedules


def schedule_map(schedule: Sequence[Clear]) -> dict[int, int]:
    return {c.gap: c.zone for c in schedule}


def simulate(increments: Sequence[Sequence[float]],
            schedule: Sequence[Clear] | dict[int, int],
            n_frames: int | None = None) -> list[list[float]]:
    """Return post-write residual matrix ``R[frame][zone]`` for one cycle.

    Checkpoints are taken immediately after each frame write and BEFORE the
    gap that follows that frame, so a clear in gap k cannot rescue the
    frame-k checkpoint.  The clear then zeroes the zone's surviving value
    going into frame k+1.  Every cycle starts at zero because the fixed
    end-of-cycle full-white reset ran after frame 6.

    ``schedule`` is either a sequence of :class:`Clear` or a mapping
    ``gap label -> zone index``.
    """
    inc = [list(map(float, row)) for row in increments]
    n_frames = n_frames or len(inc)
    n_zones = len(inc[0]) if inc else 0
    if isinstance(schedule, dict):
        clear_at = {int(k): int(v) for k, v in schedule.items()}
    else:
        clear_at = schedule_map(schedule)
    residual = [0.0] * n_zones
    matrix: list[list[float]] = []
    for frame in range(n_frames):
        for z in range(n_zones):
            residual[z] += inc[frame][z]
        matrix.append([round(v, 3) for v in residual])
        gap = frame + 1  # gap labelled by the frame just written
        if gap in clear_at:
            residual[clear_at[gap]] = 0.0
    return matrix


def evaluate(matrix: Sequence[Sequence[float]], limit_dn: float = LIMIT_DN
             ) -> dict[str, Any]:
    """Per-zone pass/fail against the mean-DN limit at every frame."""
    n_frames = len(matrix)
    n_zones = len(matrix[0]) if matrix else 0
    zones: list[dict[str, Any]] = []
    violations: list[dict[str, Any]] = []
    for z in range(n_zones):
        values = [matrix[f][z] for f in range(n_frames)]
        worst = max(values, key=lambda v: abs(v)) if values else 0.0
        passing = all(abs(v) <= limit_dn + 1e-9 for v in values)
        zone_violations = [
            {"frame": f + 1, "residual_dn": values[f],
             "over_dn": round(abs(values[f]) - limit_dn, 3)}
            for f in range(n_frames) if abs(values[f]) > limit_dn + 1e-9
        ]
        violations.extend({"zone_index": z, **v} for v in zone_violations)
        zones.append({"zone_index": z, "values_dn": values,
                      "max_abs_dn": round(abs(worst), 3),
                      "guaranteed": passing, "violations": zone_violations})
    return {"limit_dn": limit_dn, "zones": zones,
            "violations": violations,
            "guaranteed_zone_indexes": [z["zone_index"] for z in zones if z["guaranteed"]]}


def schedule_record(schedule: Sequence[Clear], increments, zones, limit_dn) -> dict[str, Any]:
    matrix = simulate(increments, schedule)
    verdict = evaluate(matrix, limit_dn)
    return {
        "clears": len(schedule),
        "schedule": [c.as_dict(zones) for c in schedule],
        "gap_zone_map": {str(c.gap): zones[c.zone]["id"] for c in schedule},
        "per_frame_residual_dn": matrix,
        "zone_verdicts": verdict["zones"],
        "guaranteed_zone_ids": [zones[i]["id"] for i in verdict["guaranteed_zone_indexes"]],
        "violations": verdict["violations"],
        "violation_checkpoints": len(verdict["violations"]),
        "worst_over_dn": round(max((v["over_dn"] for v in verdict["violations"]), default=0.0), 3),
    }


def solve(increments: Sequence[Sequence[float]],
          zones: Sequence[dict[str, Any]] = DEFAULT_ZONES,
          limit_dn: float = LIMIT_DN,
          max_clears: int = MAX_CLEARS_PER_CYCLE) -> dict[str, Any]:
    """Exhaustively rank every legal single-script schedule.

    Objective lexicographically:
      1. maximise the number of zones guaranteed on every frame;
      2. among identical guaranteed zone sets, minimise clears (power);
      3. minimise failing checkpoints, then worst exceedance;
      4. deterministic gap/zone ordering.
    """
    zones = normalize_zones(zones)
    candidates = [
        schedule_record(sched, increments, zones, limit_dn)
        for sched in enumerate_schedules(len(increments), len(zones), max_clears)
    ]

    def rank_key(cand: dict[str, Any]) -> tuple:
        guaranteed = tuple(cand["guaranteed_zone_ids"])
        # Sort guaranteed ids in the canonical zone order.
        order = {z["id"]: i for i, z in enumerate(zones)}
        gset = tuple(sorted(guaranteed, key=lambda zid: order[zid]))
        sched_key = tuple((row["gap"], row["clear_zone_id"]) for row in cand["schedule"])
        return (-len(gset), cand["clears"], cand["violation_checkpoints"],
                -cand["worst_over_dn"], gset, sched_key)

    ranked = sorted(candidates, key=rank_key)
    adopted = ranked[0]

    # Achievable scope: minimum clears to guarantee each zone subset.
    scope: dict[str, Any] = {}
    for cand in candidates:
        key = "+".join(cand["guaranteed_zone_ids"]) or "none"
        entry = scope.get(key)
        if entry is None or cand["clears"] < entry["min_clears"]:
            scope[key] = {"guaranteed_zones": cand["guaranteed_zone_ids"],
                          "min_clears": cand["clears"],
                          "adopted_schedule": cand["schedule"]}
    return {
        "schema": SCHEMA,
        "frames_per_cycle": len(increments),
        "limit_dn": limit_dn,
        "max_local_clears_per_cycle": max_clears,
        "zones": [{"id": z["id"], "name": z["name"], "origin": z["origin"],
                   "width": z["width"], "height": z["height"]} for z in zones],
        "increments_dn": [list(row) for row in increments],
        "baseline_no_clear": schedule_record((), increments, zones, limit_dn),
        "candidate_count": len(candidates),
        "candidates_ranked": ranked,
        "achievable_scope": scope,
        "adopted": adopted,
        "all_zones_guaranteed": len(adopted["guaranteed_zone_ids"]) == len(zones),
    }


# ---------------------------------------------------------------------------
# Controller-facing exports
# ---------------------------------------------------------------------------

def gap_table_rows(adopted: dict[str, Any], zones: Sequence[dict[str, Any]]
                    ) -> list[dict[str, str]]:
    zone_by_id = {z["id"]: z for z in zones}
    rows: list[dict[str, str]] = []
    for row in adopted["schedule"]:
        zid = row["clear_zone_id"]
        gap = int(row["gap"])
        rows.append({
            "gap_label_after_frame": str(gap),
            "frame_just_written": str(gap),
            "gap_id": f"gap-{gap}",
            "clear_zone_id": zid,
            "clear_zone_name": zone_by_id[zid]["name"],
            "controller_command": f"LOCAL_CLEAR zone={zid}",
            "effect": f"Reset {zone_by_id[zid]['name']} sample zone residual to 0 DN",
            "following_frame": str(gap + 1),
        })
    return rows


def write_gap_table_csv(rows: Sequence[dict[str, str]], path: str | Path) -> Path:
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8-sig", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=GAP_CSV_COLUMNS)
        writer.writeheader()
        for row in rows:
            writer.writerow({k: row.get(k, "") for k in GAP_CSV_COLUMNS})
    return path


def gap_table_csv_bytes(rows: Sequence[dict[str, str]]) -> bytes:
    import io
    buffer = io.StringIO()
    writer = csv.DictWriter(buffer, fieldnames=GAP_CSV_COLUMNS)
    writer.writeheader()
    for row in rows:
        writer.writerow({k: row.get(k, "") for k in GAP_CSV_COLUMNS})
    return buffer.getvalue().encode("utf-8")


def controller_script(plan: dict[str, Any], end_wait_ms: int | None = None) -> dict[str, Any]:
    """Assemble the single resident cyclic script for the screen controller."""
    adopted = plan["adopted"]
    zones = plan["zones"]
    clear_at = {int(row["gap"]): row["clear_zone_id"] for row in adopted["schedule"]}
    steps: list[dict[str, Any]] = []
    for frame in range(1, plan["frames_per_cycle"] + 1):
        steps.append({"op": "WRITE_PAGE", "frame": frame,
                      "page_order": frame,
                      "note": f"Write fixed carousel page {frame}/"
                              f"{plan['frames_per_cycle']} in the fixed order"})
        if frame < plan["frames_per_cycle"] and frame in clear_at:
            zid = clear_at[frame]
            steps.append({
                "op": "LOCAL_CLEAR",
                "gap_label": frame,
                "after_frame": frame,
                "before_frame": frame + 1,
                "zone_id": zid,
                "zone_name": next(z["name"] for z in zones if z["id"] == zid),
                "command": f"LOCAL_CLEAR zone={zid}",
                "guard": "One gap, one clear, one zone; neighbouring clear gaps "
                         "are never adjacent; at most two clears per cycle.",
            })
    steps.append({
        "op": "END_OF_CYCLE_FULL_WHITE_RESET",
        "after_frame": plan["frames_per_cycle"],
        "wait_ms": end_wait_ms,
        "command": "WAIT_FIXED_THEN_FULL_SCREEN_WHITE",
        "requirement": "Fixed local wait then one full-screen white reset; both "
                       "sample zones return to 0 DN before the next cycle. This "
                       "reset is fixed and must not be relocated into a middle gap.",
        "verify": "Both white sample zones read ~0 DN (within camera/DN noise).",
    })
    return {
        "script_id": "eink-call-screen-cycle-gsb93",
        "resident_scripts": 1,
        "repeat": "Identical schedule every cycle; no per-round adaptation.",
        "threshold_dn": plan["limit_dn"],
        "clear_gap_table": adopted["schedule"],
        "steps": steps,
        "predicted_post_frame_residual_dn": {
            z["id"]: zverdict["values_dn"]
            for z, zverdict in zip(zones, adopted["zone_verdicts"])},
        "guaranteed_zone_ids": adopted["guaranteed_zone_ids"],
        "all_zones_guaranteed": plan["all_zones_guaranteed"],
    }


def render_markdown(plan: dict[str, Any], *, calibration_provenance: str = "",
                    end_wait_ms: int | None = None) -> str:
    adopted = plan["adopted"]
    zones = plan["zones"]
    script = controller_script(plan, end_wait_ms)
    lines: list[str] = []
    lines.append("# EInkBench 循环刷新脚本（GSB-93 六帧样卡）")
    lines.append("")
    lines.append(f"- 阈值：**{plan['limit_dn']:g} DN**（沿白样区 signed mean DN，"
                 "越暗记正、越亮记负）")
    lines.append(f"- 每周期帧数：{plan['frames_per_cycle']}；每周期局部清除上限："
                 f"{plan['max_local_clears_per_cycle']} 次；空档以其前面刚写完的帧号命名")
    lines.append("- 约束：一个空档最多清一次、只清一个区；相邻空档不得都清；"
                 "周期末固定等待后一次全屏回白，两区归零才进下一轮，该回白不可挪到中间")
    if calibration_provenance:
        lines.append(f"- 原样校准来源：{calibration_provenance}")
    lines.append("")
    lines.append("## 1. 原样读到的逐帧增量（有符号 mean DN）")
    lines.append("")
    header = "| 步/帧 | " + " | ".join(f"{z['name']} `{z['id']}`" for z in zones) + " |"
    sep = "| --- | " + " | ".join("---" for _ in zones) + " |"
    lines += [header, sep]
    for f, row in enumerate(plan["increments_dn"], start=1):
        lines.append(f"| {f} | " + " | ".join(f"{v:+.3f}" for v in row) + " |")
    lines.append("")
    lines.append("> 增量 = 该步从稳定白单独写入后，原照白样区 "
                 "mean(L_白参考 − L_该步)；与 EInkBench 报告测量表同值。")
    lines.append("")
    lines.append("## 2. 采用的清除空档（实际交给屏控器）")
    lines.append("")
    if adopted["schedule"]:
        lines.append("| 清除空档 | 前面刚写完 | 清除区域 | 控制器命令 | 清后效果 |")
        lines.append("| --- | --- | --- | --- | --- |")
        for row in gap_table_rows(adopted, zones):
            lines.append(f"| gap {row['gap_label_after_frame']} | 第 "
                         f"{row['frame_just_written']} 帧后 | "
                         f"{row['clear_zone_name']}（`{row['clear_zone_id']}`） | "
                         f"`{row['controller_command']}` | 该区余影归零，再加下一帧增量 |")
    else:
        lines.append("无需局部清除：不安排任何空档清除。")
    lines.append("")
    lines.append(f"本脚本共 **{adopted['clears']}** 次局部清除"
                 f"（枚举了 {plan['candidate_count']} 种合法单脚本后按"
                 "「保证区数最多 → 清除最少 → 违例最少」选定）。")
    lines.append("")
    lines.append("## 3. 预计逐帧余影（每帧写完后、该帧后空档清除前的检查点）")
    lines.append("")
    head_cells = ["帧"]
    for z in zones:
        head_cells += [f"{z['name']} 余影 DN", "判定"]
    lines.append("| " + " | ".join(head_cells) + " |")
    lines.append("| " + " | ".join(["---"] * len(head_cells)) + " |")
    matrix = adopted["per_frame_residual_dn"]
    for f in range(plan["frames_per_cycle"]):
        cells = [str(f + 1)]
        for z_index in range(len(zones)):
            value = matrix[f][z_index]
            ok = abs(value) <= plan["limit_dn"] + 1e-9
            cells += [f"{value:+.3f}", "✅ 合限" if ok else "❌ 超限"]
        lines.append("| " + " | ".join(cells) + " |")
    lines.append("")
    lines.append("## 4. 保证范围")
    lines.append("")
    if plan["all_zones_guaranteed"]:
        lines.append(f"✅ **两区在每一帧写完后 mean DN 余影绝对值都 ≤ "
                     f"{plan['limit_dn']:g}，标题区与号码区在整个循环中每一帧都可用。**")
    else:
        guaranteed = set(adopted["guaranteed_zone_ids"])
        for z, verdict in zip(zones, verdicts):
            if z["id"] in guaranteed:
                lines.append(f"✅ **{z['name']}（`{z['id']}`）：每一帧都合限，循环全程保证可用。**")
            else:
                bad = ", ".join(
                    f"第 {v['frame']} 帧 {v['residual_dn']:+.3f} DN"
                    f"（超 {v['over_dn']:.3f}）" for v in verdict["violations"])
                lines.append(f"⚠️ **{z['name']}（`{z['id']}`）：不保证全程可用；"
                             f"不保证帧：{bad or '无'}。**")
    lines.append("")
    lines.append("### 不清除基线对照")
    base = plan["baseline_no_clear"]
    lines.append("")
    lines.append("| 区 | 无清除时各帧余影 DN | 最大绝对余影 | 是否全程合限 |")
    lines.append("| --- | --- | --- | --- |")
    for z, zv in zip(zones, base["zone_verdicts"]):
        values = ", ".join(f"{v:+.3f}" for v in zv["values_dn"])
        lines.append(f"| {z['name']} | {values} | {zv['max_abs_dn']:.3f} | "
                     f"{'是' if zv['guaranteed'] else '否'} |")
    lines.append("")
    lines.append("## 5. 屏控器常驻脚本（同一脚本用于以后每一轮、同规格换屏同样装载）")
    lines.append("")
    lines.append("```text")
    for step in script["steps"]:
        if step["op"] == "WRITE_PAGE":
            lines.append(f"WRITE_PAGE frame={step['frame']}   # 固定页序第 {step['frame']} 页")
        elif step["op"] == "LOCAL_CLEAR":
            lines.append(f"GAP after_frame={step['gap_label']}: {step['command']}   "
                         f"# 只清 {step['zone_name']} 一个区；清除后从 0 开始写第 "
                         f"{step['before_frame']} 帧")
        else:
            wait = f"wait_ms={step['wait_ms']} " if step["wait_ms"] is not None else "wait=<本机固定等待> "
            lines.append(f"END_CYCLE: {wait}{step['command']}   # 全屏回白，两区归零后再进下一轮")
    lines.append("```")
    lines.append("")
    lines.append("## 6. 试跑放行核对（两轮独立实拍时）")
    lines.append("")
    lines.append("1. 连续两轮截图逐张标注轮次与帧/步；每轮末尾有白尾照；")
    lines.append("2. 控制器实际发出的清除工步与上表的空档、区域完全一致，且无额外清除；")
    lines.append("3. 两轮白尾照中两个白样区 mean DN 均回到 0（噪声内）；")
    lines.append(f"4. 承诺区每帧实读 signed mean 绝对值 ≤ {plan['limit_dn']:g} DN；")
    lines.append("5. 任一不符按首处退回；记录/应拍缺失先待补。")
    lines.append("")
    return "\n".join(lines)


def write_deliverables(plan: dict[str, Any], out_dir: str | Path,
                       *, provenance: str = "", end_wait_ms: int | None = None
                       ) -> dict[str, Path]:
    out = Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)
    rows = gap_table_rows(plan["adopted"], plan["zones"])
    paths = {
        "plan_json": out / "refresh_plan.json",
        "gap_csv": write_gap_table_csv(rows, out / "controller_gap_table.csv"),
        "script_json": out / "cycle_controller_script.json",
        "markdown": out / "REFRESH_SCRIPT.md",
    }
    archive = dict(plan)
    archive["calibration_provenance"] = provenance
    archive["gap_table"] = rows
    archive["controller_script"] = controller_script(plan, end_wait_ms)
    paths["plan_json"].write_text(
        json.dumps(archive, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    paths["script_json"].write_text(
        json.dumps(archive["controller_script"], ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8")
    paths["markdown"].write_text(
        render_markdown(plan, calibration_provenance=provenance, end_wait_ms=end_wait_ms),
        encoding="utf-8")
    return paths
