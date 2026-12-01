"""Issue and adjudicate the warranty card that travels with the display.

The factory keeps the photos and the full inspection report.  A warranty card
only carries identification plus exactly two lines of measurement evidence:
each line names a continuous run of sample points and how many of them show
dark afterimage.  No eight-point detail, image data or unrelated measurement is
ever written to a card, and after-sales adjudication never opens a photo.
"""

import itertools
import math
from uuid import uuid4

from image_lab.validation import Invalid

from . import model, residual

POINT_COUNT = 8
EVIDENCE_LINES = 2


def _run(start, end, flags):
    return {"start": start, "end": end, "dark": sum(flags[start - 1:end])}


def feasible_vectors(lines):
    """All eight-point bit patterns compatible with the two literal counts."""
    vectors = []
    for bits in itertools.product((0, 1), repeat=POINT_COUNT):
        if all(sum(bits[line["start"] - 1:line["end"]]) == line["dark"] for line in lines):
            vectors.append(bits)
    return vectors


def _hides_detail(lines):
    """The card leaks the full eight-point detail only when it is unique."""
    return len(feasible_vectors(lines)) > 1


def choose_segments(flags):
    """Pick the two continuous runs written onto the card.

    The first run is the longest run with no dark point (a clean section that
    lets a normal screen leave without return), the second is the shortest run
    that contains every dark point (the precise evidence for a genuine small
    defect).  Runs are stored as inclusive one-based point numbers.  Whenever
    the two literal counts would uniquely determine all eight sample points,
    one run is shortened so the card keeps genuine ambiguity instead.
    """
    positions = [index for index, dark in enumerate(flags) if dark]
    if not positions:
        clean = {"start": 1, "end": POINT_COUNT, "dark": 0}
        return [clean, dict(clean)]

    defect_span = [positions[0] + 1, positions[-1] + 1]
    clean_span = None
    start = 0
    for index, dark in enumerate(flags + [True]):
        if dark:
            run = index - start
            if run > 0 and (clean_span is None or run > clean_span[1] - clean_span[0] + 1):
                clean_span = [start + 1, index]
            start = index + 1

    def build(clean, defect):
        lines = []
        if clean is not None and clean[1] >= clean[0]:
            lines.append(_run(clean[0], clean[1], flags))
        lines.append(_run(defect[0], defect[1], flags))
        if len(lines) < EVIDENCE_LINES:
            lines.insert(0, dict(lines[0]))
        return lines

    if clean_span is not None:
        lines = build(clean_span, defect_span)
        if _hides_detail(lines) and len({(l["start"], l["end"]) for l in lines}) > 1:
            return lines
        # Shorten the clean run from an interior edge to leave one free point.
        if clean_span[1] - clean_span[0] + 1 >= 2:
            clean = list(clean_span)
            if clean[0] > 1:
                clean[0] += 1
            else:
                clean[1] -= 1
            lines = build(clean, defect_span)
            if _hides_detail(lines):
                return lines

    # No usable clean run, or shortening it was not enough: shrink the defect
    # run from either end while it still contains at least one dark point.
    for left in range(defect_span[0], positions[-1] + 1):
        for right in range(defect_span[1], positions[0], -1):
            if right - left + 1 < 1:
                continue
            lines = build(clean_span, [left, right])
            if len({(l["start"], l["end"]) for l in lines}) < 2:
                continue
            if _hides_detail(lines):
                return lines
    raise Invalid("This zone cannot certify two independent evidence runs; choose another zone.")


def sample_line(zone):
    """Central row and the eight equally spaced column positions."""
    x, y = zone["origin"]
    width = zone["width"]
    row = math.floor(y + zone["height"] / 2)
    columns = [math.floor(x + k * (width - 1) / (POINT_COUNT - 1)) for k in range(POINT_COUNT)]
    return row, columns


def dark_points(record, library, zone):
    """Evaluate the eight sample points against the report's own threshold."""
    capture_id = record["settings"]["capture"]
    if capture_id is None:
        raise Invalid("Open a saved report before issuing a warranty card.")
    reference_path, capture_path = library.paths(record, capture_id)
    reference = residual.pixels(reference_path)
    capture = residual.pixels(capture_path)
    delta = residual.image_delta(reference, capture)
    limit = record["settings"]["limit"]
    row, columns = sample_line(zone)
    flags = [bool(delta[row, column] >= limit) for column in columns]
    return flags, row, columns


def zone_in(record, zone_index):
    zones = record["settings"]["zones"]
    if not isinstance(zone_index, int) or not 0 <= zone_index < len(zones):
        raise Invalid("Choose one of the report's inspection zones.")
    zone = zones[zone_index]
    if zone["width"] < POINT_COUNT:
        raise Invalid("The chosen inspection zone must be at least eight pixels wide.")
    return zone


def issue(record, library, zone_index, report_id):
    zone = zone_in(record, zone_index)
    flags, row, columns = dark_points(record, library, zone)
    lines = choose_segments(flags)
    shot = model.find_frame(record, record["settings"]["capture"])
    return {
        "id": uuid4().hex,
        "report_id": report_id,
        "sample": record["title"],
        "capture": {"id": shot["id"], "filename": shot["filename"],
                    "wait": shot["wait"], "trial": shot["trial"], "pattern": shot["pattern"]},
        "zone": {"index": zone_index, "name": zone["name"], "origin": list(zone["origin"]),
                 "width": zone["width"], "height": zone["height"], "row": row,
                 "columns": columns},
        "threshold": record["settings"]["limit"],
        "evidence": lines,
    }


def card_line(line):
    if not isinstance(line, dict):
        raise Invalid("Each evidence line must name a continuous point run.")
    start = model.number(line.get("start"), 1, POINT_COUNT, "Start point", True)
    end = model.number(line.get("end"), 1, POINT_COUNT, "End point", True)
    if start > end:
        raise Invalid("A point run cannot end before it starts.")
    length = end - start + 1
    dark = model.number(line.get("dark"), 0, length, "Dark point count", True)
    return {"start": start, "end": end, "dark": dark, "length": length}


def validate(card):
    if not isinstance(card, dict) or card.get("evidence") is None or len(card["evidence"]) != EVIDENCE_LINES:
        raise Invalid("A warranty card holds exactly two evidence lines.")
    lines = [card_line(line) for line in card["evidence"]]
    identity = card.get("zone")
    if not isinstance(identity, dict):
        raise Invalid("The card must identify its inspection zone.")
    return lines


def adjudicate(card, start, end, allowance):
    """Decide a claim from the two card lines alone, without any photo.

    After-sales picks any continuous run inside one of the two printed
    evidence ranges and states how many dark points it tolerates there.  Every
    eight-point pattern compatible with the two literal counts is considered;
    the run's dark count is bounded over those patterns.
    """
    lines = validate(card)
    start = model.number(start, 1, POINT_COUNT, "Start point", True)
    end = model.number(end, 1, POINT_COUNT, "End point", True)
    if start > end:
        raise Invalid("A point run cannot end before it starts.")
    containing = next((line for line in lines
                       if line["start"] <= start and end <= line["end"]), None)
    if containing is None:
        raise Invalid("Choose a continuous run printed within one of the two evidence lines.")
    allowance = model.number(allowance, 0, POINT_COUNT, "Allowed dark points", True)
    if allowance > end - start + 1:
        raise Invalid("The run has fewer points than that allowance.")

    counts = [sum(bits[start - 1:end]) for bits in feasible_vectors(lines)]
    minimum, maximum = min(counts), max(counts)

    if maximum <= allowance:
        verdict = "release"
    elif minimum > allowance:
        verdict = "claim"
    else:
        verdict = "return"
    return {
        "verdict": verdict,
        "run": {"start": start, "end": end, "length": end - start + 1},
        "allowance": allowance,
        "minimum_dark": minimum,
        "maximum_dark": maximum,
    }
