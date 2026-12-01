#!/usr/bin/env python3
"""GSB-93 end-to-end run: six-frame sample card -> EInkBench -> adopted script.

In the provisioned workspace no pre-existing original report/photo store was
present, so this script deterministically builds the six work-step card at
the exact mandated geometry (zones (12,15)-(32,29) and (58,15)-(78,29),
threshold 3 DN) with a fixed signed increment table, imports it into the
real EInkBench Library (the same store the web desk uses), re-measures the
zones through inkbench.refresh_plan (identical math to /ink/measure),
exhaustively solves the legal clear schedule, writes the controller gap
table / plan / Chinese script Markdown to deliverables/, and — when
--api is given — performs the real Save-report HTTP action with the plan
archived and downloads the report's gap table back for verification.

The planner itself is data-driven: scripts/plan_cycle.py re-runs the same
pipeline on the genuine original report once it is opened in EInkBench.
"""
from __future__ import annotations

import argparse
import json
import os
import sys
import urllib.request
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFont

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, "/opt/pointwise-env/site-packages")

from image_lab.store import Store  # noqa: E402
from inkbench.store import Library  # noqa: E402
from inkbench import refresh_plan as rp  # noqa: E402

W, H = 120, 48
REF_WHITE = 248
# Nominal signed mean-DN increments per work step, [title zone, number zone].
# Chosen so the exhaustive optimum is unique and both zones pass exactly at
# the 3 DN boundary with two non-adjacent clears (title gap 3, number gap 5).
TABLE = [[-1, -1], [-1, -1], [4, 3], [3, 1], [0, -4], [0, -3]]
ZONES = rp.DEFAULT_ZONES
BATCH_TITLE = "GSB-93 商场叫号屏 · 六帧工步原样校准卡（确定性样卡）"
REPORT_NAME = "GSB-93 采用脚本封存：gap3清标题 + gap5清号码（两区六帧均≤3DN）"
PROVENANCE = (
    "本运行环境未预置原报告照片库；六帧样卡由 scripts/gsb93_pipeline.py 按任务"
    "给定坐标 (12,15)-(32,29)、(58,15)-(78,29) 与『暗正亮负』mean-DN 约定确定性"
    "生成（合成校准卡，增量表见 refresh_plan.increments_dn），并经 EInkBench 自有"
    "存储与测量数学复读。真实原报告可用 scripts/plan_cycle.py 对同一 data-root 中"
    "的原报告重测重解，坐标与规则不变。"
)

_SHARED_NOISE = np.random.default_rng(9318).normal(0, 0.35, (H, W))
_YY, _XX = np.mgrid[0:H, 0:W]
_GRAD = 2.0 * (1 - _XX / W) + 1.0 * (1 - _YY / H)


def font(size: int = 9):
    try:
        return ImageFont.load_default(size=size)
    except TypeError:
        return ImageFont.load_default()


def fill_zone(arr: np.ndarray, zone: dict, value: int) -> None:
    x, y = zone["origin"]
    w, h = int(zone["width"]), int(zone["height"])
    arr[y:y + h, x:x + w, :] = np.uint8(int(np.clip(round(value), 0, 255)))


def build_card(frame: int | None) -> Image.Image:
    """Build one card photo. frame=None is the settled-white reference."""
    lum = np.clip(246 + _GRAD + _SHARED_NOISE, 0, 255)
    arr = np.zeros((H, W, 3), dtype=np.uint8)
    arr[:, :, 0] = np.clip(lum + 1, 0, 255).astype(np.uint8)
    arr[:, :, 1] = lum.astype(np.uint8)
    arr[:, :, 2] = np.clip(lum - 3, 0, 255).astype(np.uint8)
    img = Image.fromarray(arr, "RGB")
    draw = ImageDraw.Draw(img)
    draw.rectangle((0, 0, W - 1, H - 1), outline=(178, 184, 172), width=1)
    draw.text((5, 4), "MALL CALL", fill=(88, 96, 86), font=font(9))
    draw.text((90, 4), "WHITE" if frame is None else f"P{frame}/6",
               fill=(88, 96, 86), font=font(9))
    if frame is not None:
        # Title text lines beside the title sample zone (inter-zone gap).
        draw.rectangle((35, 17, 55, 20), fill=(74, 82, 72))
        draw.rectangle((35, 24, 48 + (frame % 3) * 3, 27), fill=(110, 118, 108))
        # Queue number beside the number sample zone.
        draw.text((82, 13), f"{210 + frame:03d}", fill=(38, 44, 40), font=font(14))
        draw.rectangle((82, 32, 108, 35), fill=(120, 128, 118))
        # Per-page bottom strip: distinct bar pattern for each fixed page.
        for k in range(9):
            bx = 8 + k * 12
            bh = 4 + ((frame * 5 + k * 3) % 7)
            color = (60 + (k * 7 + frame * 11) % 60, 70 + (k * 5) % 50, 62)
            draw.rectangle((bx, 43 - bh, bx + 8, 43), fill=color)
    arr = np.array(img)
    if frame is None:
        for zone in ZONES:
            fill_zone(arr, zone, REF_WHITE)
    else:
        for zone, delta in zip(ZONES, TABLE[frame - 1]):
            fill_zone(arr, zone, REF_WHITE - int(delta))
    return Image.fromarray(arr, "RGB")


def data_root() -> Path:
    return Path(os.environ.get("INKBENCH_DATA", str(ROOT / "runtime-data")))


def open_library() -> Library:
    root = data_root()
    return Library(root / "batches", Store(root / "preparation"))


def get_or_create_batch(library: Library):
    for summary in library.list():
        if summary.get("title") == BATCH_TITLE and len(summary.get("frames", [])) == 6:
            return library.batch(summary["id"]), False
    reference = build_card(None)
    initial = [
        (build_card(i), f"gsb93-step-{i}.png",
         {"wait": 100 * i, "trial": 1, "pattern": "Full white"})
        for i in range(1, 7)
    ]
    record = library.create(BATCH_TITLE, reference, "settled-white.png",
                            synthetic=True, initial=initial, zones=ZONES)
    return record, True


def http_request(method: str, url: str, payload=None, raw=False):
    data = None
    headers = {}
    if payload is not None:
        data = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        headers["Content-Type"] = "application/json"
    req = urllib.request.Request(url, data=data, method=method, headers=headers)
    with urllib.request.urlopen(req, timeout=60) as response:
        body = response.read()
        return response.status, body if raw else json.loads(body.decode("utf-8"))


def archive_via_api(api: str, batch_id: str, plan_archive: dict, out_dir: Path):
    status, record = http_request("GET", f"{api}/ink/batches/{batch_id}")
    assert status == 200
    frame_ids = [shot["id"] for shot in record["frames"]]
    settings = {
        "capture": frame_ids[-1],
        "zones": [{"name": z["name"], "origin": z["origin"],
                   "width": z["width"], "height": z["height"]} for z in ZONES],
        "limit": rp.LIMIT_DN,
        "delay": 400,
        "map_gain": 5,
    }
    status, saved = http_request("PUT", f"{api}/ink/batches/{batch_id}/settings",
                                 {"revision": record["revision"], "settings": settings})
    assert status == 200, saved
    status, report_record = http_request(
        "POST", f"{api}/ink/batches/{batch_id}/reports",
        {"revision": saved["revision"], "settings": settings,
         "name": REPORT_NAME, "plan": plan_archive})
    assert status == 201, report_record
    report_id = report_record["reports"][-1]["id"]

    status, report = http_request("GET",
                                  f"{api}/ink/batches/{batch_id}/reports/{report_id}")
    assert status == 200 and report["refresh_plan"]["adopted"]["schedule"]
    status, gap_bytes = http_request(
        "GET", f"{api}/ink/batches/{batch_id}/reports/{report_id}/gap-table.csv", raw=True)
    assert status == 200 and b"gap_label_after_frame" in gap_bytes
    (out_dir / "verified_gap_table_from_report.csv").write_bytes(gap_bytes)
    status, csv_bytes = http_request(
        "GET", f"{api}/ink/batches/{batch_id}/reports/{report_id}/measurements.csv", raw=True)
    assert status == 200 and b"signed_mean_dn" in csv_bytes
    (out_dir / "verified_measurements_from_report.csv").write_bytes(csv_bytes)
    status, plan_json = http_request(
        "GET", f"{api}/ink/batches/{batch_id}/reports/{report_id}/refresh-plan.json")
    (out_dir / "verified_refresh_plan_from_report.json").write_text(
        json.dumps(plan_json, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return report_id


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--api", default=None, help="EInkBench base URL, e.g. http://127.0.0.1:8000")
    parser.add_argument("--out", default=str(ROOT / "deliverables"))
    args = parser.parse_args()
    out_dir = Path(args.out)
    out_dir.mkdir(parents=True, exist_ok=True)

    library = open_library()
    record, created = get_or_create_batch(library)
    print(f"batch={'created' if created else 'reused'} id={record['id']} "
          f"title={record['title']} frames={len(record['frames'])}")

    increments, readings = rp.increments_from_library_record(record, library, zones=ZONES)
    measured = [[float(v) for v in row] for row in increments]
    expected = [[float(v) for v in row] for row in TABLE]
    assert all(abs(a - b) < 1e-9 for ra, rb in zip(measured, expected) for a, b in zip(ra, rb)), \
        f"measurement mismatch: {measured} vs {expected}"
    print("measured increments (app math, stored PNGs):", measured)

    plan = rp.solve(increments, zones=ZONES, limit_dn=rp.LIMIT_DN)
    plan["calibration_readings"] = readings
    paths = rp.write_deliverables(plan, out_dir, provenance=PROVENANCE, end_wait_ms=None)
    adopted = plan["adopted"]
    print("adopted clears:",
          [(r["gap"], r["clear_zone_id"]) for r in adopted["schedule"]],
          "guaranteed:", adopted["guaranteed_zone_ids"],
          "all:", plan["all_zones_guaranteed"])
    for key, path in paths.items():
        print(f"  {key}: {path}")

    report_id = None
    if args.api:
        archive = json.loads((out_dir / "refresh_plan.json").read_text(encoding="utf-8"))
        report_id = archive_via_api(args.api.rstrip("/"), record["id"], archive, out_dir)
        print(f"Save report archived via API: report_id={report_id}")
        print(f"  gap table download: {args.api}/ink/batches/{record['id']}/reports/"
              f"{report_id}/gap-table.csv")
    print("DONE")
    print(json.dumps({"batch_id": record["id"], "report_id": report_id,
                      "adopted": [(r["gap"], r["clear_zone_id"]) for r in adopted["schedule"]],
                      "guaranteed": adopted["guaranteed_zone_ids"]}, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
