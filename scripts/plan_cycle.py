#!/usr/bin/env python3
"""Re-measure an EInkBench batch/report and solve the cyclic clear schedule.

This is the reusable entry point for "换一批同规格屏也能用": point it at an
EInkBench data root (the same ``INKBENCH_DATA`` the desk serves) and either
a batch id or a saved report id.  It reads the six work-step photos in their
stored order, measures the two mandated white sample zones with the exact
EInkBench mean-DN sign convention, enumerates every legal single-script
clear schedule, and writes the adopted gap table, full plan and a Chinese
controller script Markdown.

Examples
--------
python scripts/plan_cycle.py --data-root runtime-data --batch <batch-id> --out deliverables
python scripts/plan_cycle.py --data-root runtime-data --batch <batch-id> \
    --report <report-id> --out deliverables
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, "/opt/pointwise-env/site-packages")

from image_lab.store import Store  # noqa: E402
from inkbench.store import Library  # noqa: E402
from inkbench import refresh_plan as rp  # noqa: E402


def load_record(library: Library, batch_id: str, report_id: str | None):
    if report_id:
        report = library.report(batch_id, report_id)
        return report["batch"], report.get("refresh_plan")
    return library.batch(batch_id), None


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data-root", default=str(ROOT / "runtime-data"),
                        help="INKBENCH_DATA root (batches/ and preparation/)")
    parser.add_argument("--batch", required=True, help="EInkBench batch id (32 hex)")
    parser.add_argument("--report", default=None, help="Optional saved report id")
    parser.add_argument("--out", default=str(ROOT / "deliverables"),
                        help="Directory for plan.json / gap CSV / script MD")
    parser.add_argument("--limit", type=float, default=rp.LIMIT_DN, help="DN limit (3)")
    parser.add_argument("--max-clears", type=int, default=rp.MAX_CLEARS_PER_CYCLE)
    parser.add_argument("--end-wait-ms", type=int, default=None,
                        help="Fixed end-of-cycle white-reset wait, if known")
    parser.add_argument("--provenance", default="", help="Calibration provenance note")
    args = parser.parse_args()

    data_root = Path(args.data_root)
    library = Library(data_root / "batches", Store(data_root / "preparation"))
    record, archived_plan = load_record(library, args.batch, args.report)

    settings_zones = record.get("settings", {}).get("zones") or []
    zones = [
        {**rp.DEFAULT_ZONES[i], **zone} if i < len(rp.DEFAULT_ZONES) else zone
        for i, zone in enumerate(settings_zones)
    ] or list(rp.DEFAULT_ZONES)
    limit = float(record.get("settings", {}).get("limit", args.limit)) or args.limit

    increments, readings = rp.increments_from_library_record(record, library, zones)
    if len(increments) != rp.CARD_FRAMES:
        print(f"WARNING: expected {rp.CARD_FRAMES} work-step frames, got {len(increments)}",
              file=sys.stderr)

    plan = rp.solve(increments, zones=zones, limit_dn=limit, max_clears=args.max_clears)
    plan["calibration_readings"] = readings
    provenance = args.provenance or (
        f"EInkBench {'report ' + args.report if args.report else 'batch ' + args.batch}"
        f" · {record.get('title', '')} · measured with inkbench.refresh_plan")
    paths = rp.write_deliverables(plan, args.out, provenance=provenance,
                                  end_wait_ms=args.end_wait_ms)

    adopted = plan["adopted"]
    print(json.dumps({
        "batch": args.batch,
        "report": args.report,
        "title": record.get("title"),
        "frames": len(increments),
        "limit_dn": limit,
        "increments_dn": plan["increments_dn"],
        "adopted_clears": [(r["gap"], r["clear_zone_id"]) for r in adopted["schedule"]],
        "guaranteed_zone_ids": adopted["guaranteed_zone_ids"],
        "all_zones_guaranteed": plan["all_zones_guaranteed"],
        "deliverables": {k: str(v) for k, v in paths.items()},
    }, ensure_ascii=False, indent=2))
    return 0 if plan["all_zones_guaranteed"] or adopted["guaranteed_zone_ids"] else 2


if __name__ == "__main__":
    raise SystemExit(main())
