"""Measure the exported contours of the recomposed Hangul syllables."""

import re
from collections import Counter, defaultdict
from functools import lru_cache
from math import ceil, hypot, sqrt
from pathlib import Path
from statistics import median

from fontTools.ttLib import TTFont
from fontTools.varLib.models import piecewiseLinearMap, supportScalar

HERE = Path(__file__).resolve().parent
WEIGHTS = range(300, 901, 10)
INITIAL = "ㄱㄲㄴㄷㄸㄹㅁㅂㅃㅅㅆㅇㅈㅉㅊㅋㅌㅍㅎ"
MEDIAL = "ㅏㅐㅑㅒㅓㅔㅕㅖㅗㅘㅙㅚㅛㅜㅝㅞㅟㅠㅡㅢㅣ"
FINAL = "-ㄱㄲㄳㄴㄵㄶㄷㄹㄺㄻㄼㄽㄾㄿㅀㅁㅂㅄㅅㅆㅇㅈㅊㅋㅌㅍㅎ"
# SUITE component contours are exported in initial, medial, final order.
# The straight-stroke medials have verticals first, followed by horizontal bars.
FINAL_COUNT = dict(zip(FINAL, (0, 1, 2, 3, 2, 4, 6, 2, 2, 3, 4, 4, 4, 5,
                               6, 6, 2, 2, 4, 2, 4, 2, 3, 4, 2, 3, 4, 4), strict=True))
COMPOUND = "ㅘㅙㅚㅝㅞㅟㅢ"
PAIRS = "ㄳㄵㄶㄺㄻㄼㄽㄾㄿㅀㅄ"
ALIGNED = "ㄱㄲㄹㄺㄻㄼㄾㄿㅁㅂㅋㅌㅍ"
# Signed distance from the rightmost upright to the final's optical edge.
# Negative values are overhangs. Use the range of the release designs with
# room for wider paired uprights, particularly under ㅒ, ㅖ, ㅙ and ㅞ.
# ㄽ has no upright example in the release and follows the ㅅ in ㄳ.
OPTICAL_LIMITS = {
    "ㄳ": (-90, -10), "ㄴ": (-45, 8), "ㄵ": (-90, -10), "ㄶ": (-70, 10),
    "ㄷ": (-25, 6), "ㄽ": (-90, -10), "ㅀ": (-80, 10), "ㅄ": (-125, -10),
    "ㅅ": (-65, 40), "ㅆ": (-115, 10), "ㅇ": (-20, 110),
    "ㅈ": (-22, 28), "ㅊ": (-16, 22), "ㅎ": (0, 60),
}
assert set(ALIGNED).isdisjoint(OPTICAL_LIMITS)
assert set(ALIGNED).union(OPTICAL_LIMITS) == set(FINAL[1:])

# Maximum optical inset in Light–Regular, in font units. Columns correspond
# to a right arm (ㅏ), a plain outer upright (ㅣ) and paired uprights (ㅐ).
# Diagonal tips on wide clusters project beyond the upright even in Light.
LIGHT_INSET = {
    "ㄳ": (-60, -55, -40), "ㄴ": (0, 5, 5), "ㄵ": (-50, -25, -25),
    "ㄶ": (-20, -10, 0), "ㄷ": (2, 2, 2), "ㄽ": (-60, -55, -40),
    "ㅀ": (-55, -30, -10), "ㅄ": (-60, -65, -50), "ㅅ": (-15, -4, 6),
    "ㅆ": (-70, -50, -35), "ㅇ": (65, 75, 92), "ㅈ": (22, 15, 25),
    "ㅊ": (15, 15, 20), "ㅎ": (35, 50, 55),
}
assert LIGHT_INSET.keys() == OPTICAL_LIMITS.keys()

# Thin ieung finals need a more specific reference than the full range
# across weights. These originals share the same vowel and contour order.
LIGHT_IEUNG = {
    "ㅑ": "양", "ㅒ": "섕떙", "ㅕ": "병", "ㅖ": "솅", "ㅘ": "왕", "ㅙ": "좽",
    "ㅚ": "굉", "ㅝ": "풩", "ㅞ": "쉥", "ㅟ": "윙", "ㅢ": "읭",
}

# Maximum inset at Light and Regular for an ㅇ below an upright.
# The end of a descending ㅜ can constrain the horizontal placement.
IEUNG_INSETS = {
    "ㅏㅑ": (26, 24), "ㅐㅒㅔㅖ": (52, 51), "ㅓㅕㅣ": (35, 35),
    "ㅘ": (34, 31), "ㅙ": (59, 57), "ㅚ": (53, 50), "ㅢ": (51, 51),
    "ㅝ": (54, 54), "ㅞ": (63, 60), "ㅟ": (53, 50),
}

# ㅎ has a wider horizontal than the circle below it. Bring its axis
# near the corrected ㅇ in Light and Regular, measured from the upright.
HIEUH_INSETS = {
    "ㅏㅑ": (0, 2), "ㅓㅕㅣ": (6, 8), "ㅐㅒㅔㅖ": (16, 18), "ㅘ": (3, 5),
    "ㅙ": (21, 23), "ㅚㅢㅟ": (15, 17), "ㅝ": (14, 16), "ㅞ": (25, 27),
}

# These stems descend into open space, then meet a side of the final
# as it thickens. The top of its bounding box isn't a clearance limit.
SIDE_JOINS = {"ㅠㅂ", "ㅟㅂ", "ㅟㄴ", "ㅝㄴ"}

# Minimum white space under a horizontal medial, in master order.
# A long top bar needs more room than the shorter bars of a cluster
# or the three closely spaced horizontals of ㄹ and ㅌ.
BAR_GAPS = {
    "ㄱㄷㅁㅋㅍ": (76, 70, 56, 35),
    "ㄲㄳㄵ": (66, 60, 47, 28),
    "ㄹㄺㄻㄼㄽㄾㄿㅌ": (62, 57, 44, 26),
    "ㅈ": (74, 68, 51, 33),
}
BAR_MINIMUM = {final: dict(zip((300, 400, 700, 900), gaps, strict=True))
               for finals, gaps in BAR_GAPS.items() for final in finals}


# Lower ink edge of each final at the four masters, in font units.
# The round and arched forms have slightly more optical overhang.
FINAL_BASELINES = {
    "ㄱ": (-70, -73, -81, -91),
    "ㄲ": (-70, -73, -81, -91),
    "ㄳ": (-70, -74, -83, -97),
    "ㄴ": (-49, -53, -63, -77),
    "ㄵ": (-72, -74, -80, -93),
    "ㄶ": (-63, -69, -85, -106),
    "ㄷ": (-58, -62, -70, -82),
    "ㄹ": (-59, -63, -73, -85),
    "ㄺ": (-62, -66, -77, -92),
    "ㄻ": (-56, -60, -72, -87),
    "ㄼ": (-57, -61, -70, -86),
    "ㄽ": (-70, -73, -80, -90),
    "ㄾ": (-59, -63, -73, -87),
    "ㄿ": (-59, -63, -72, -82),
    "ㅀ": (-65, -69, -82, -98),
    "ㅁ": (-57, -61, -70, -82),
    "ㅂ": (-57, -61, -70, -82),
    "ㅄ": (-70, -74, -83, -97),
    "ㅅ": (-69, -73, -86, -104),
    "ㅆ": (-67, -72, -86, -103),
    "ㅇ": (-83, -89, -103, -121),
    "ㅈ": (-69, -73, -84, -100),
    "ㅊ": (-69, -73, -84, -100),
    "ㅋ": (-73, -75, -81, -90),
    "ㅌ": (-58, -62, -70, -82),
    "ㅍ": (-55, -58, -69, -82),
    "ㅎ": (-81, -86, -99, -117),
}
assert set(FINAL_BASELINES) == set(FINAL[1:])


def check_baseline(char, final, weight, tail, record):
    values = FINAL_BASELINES[final]
    target = piecewiseLinearMap(weight, dict(zip((300, 400, 700, 900), values, strict=True)))
    error = abs(bounds(tail)[1] - target)
    tolerance = 4 if final in "ㅅㅆㅇㅈㅊㅎ" else 3
    # Local gvar peaks are stored as 2.14 fixed-point values.
    if error > tolerance + 0.01:
        record(f"baseline {final}", char, weight, tolerance - error)


def flatten(points, flags):
    """Close the ring and approximate quadratic segments within 1/3 unit per axis."""
    if all(flags):
        return points + [points[0]]
    last = max(i for i, flag in enumerate(flags) if flag)
    line = [points[last]]
    for j in range(last + 1, last + len(points) + 1):
        i = j % len(points)
        if flags[i]:
            line.append(points[i])
            continue
        x, y = line[-1]
        u, v = points[i]
        next_index = (i + 1) % len(points)
        a, b = points[next_index]
        if not flags[next_index]:
            a, b = (a + u) / 2, (b + v) / 2
        steps = max(1, ceil(sqrt(.75 * max(abs(x - 2*u + a), abs(y - 2*v + b)))))
        for step in range(1, steps + 1):
            t = step / steps
            s = 1 - t
            line.append((s*s*x + 2*s*t*u + t*t*a, s*s*y + 2*s*t*v + t*t*b))
    return line


def bounds(lines):
    xs, ys = zip(*(point for line in lines for point in line))
    return min(xs), min(ys), max(xs), max(ys)


def extreme(lines, lo, hi, axis=0, sign=1):
    """Minimum or maximum ink edge inside a strip, including clipped segments."""
    best = float("inf")
    for line in lines:
        for a, b in zip(line, line[1:]):
            if a[axis] > b[axis]:
                a, b = b, a
            start, end = a[axis], b[axis]
            if start > hi or end < lo:
                continue
            p, q = sign * a[1-axis], sign * b[1-axis]
            if start < lo:
                best = min(best, p + (q-p) * (lo-start) / (end-start))
            else:
                best = min(best, p)
            if end > hi:
                best = min(best, p + (q-p) * (hi-start) / (end-start))
            else:
                best = min(best, q)
    return sign * best


def covered_arm_fraction(initial, x, y, stem, top):
    """Estimate the fraction of a left-facing arm hidden by the initial.

    Sample only the exposed part up to the upright. The rightmost edge
    gives a conservative estimate when the leg ends inside the arm.
    """
    assert x < stem and y < top
    samples = 16
    covered = 0
    for row in range(samples):
        height = y + (row + .5) * (top - y) / samples
        edge = extreme(initial, height, height, 1, -1)
        covered += max(0, min(edge, stem) - x)
    return covered / (samples * (stem - x))


def vertical_gap(lower, upper):
    """Project both ways to catch opposing corners in a 15-unit strip."""
    box_gap = bounds(upper)[1] - bounds(lower)[3]
    if box_gap >= 15:
        return box_gap
    result = float("inf")
    for lines, other, sign in ((lower, upper, 1), (upper, lower, -1)):
        for line in lines:
            for x, y in line:
                edge = extreme(other, x-15, x+15, 0, sign)
                result = min(result, sign * (edge - y))
    return result


def stem_ring_gap(tail, left, bottom, right):
    """Shortest white gap from a descending stem to the arc of ㅇ."""
    # The nearest point on a steep shoulder can be beyond the corner
    # of the stem. A vertical projection alone exaggerates the gap.
    gap = bottom - extreme(tail, left, right, 0, -1)
    if gap <= 0:
        return 0
    for path in tail:
        for (x, y), (u, v) in zip(path, path[1:]):
            dx, dy = u - x, v - y
            length2 = dx*dx + dy*dy
            if not length2:
                continue
            for edge in (left, right):
                t = ((edge - x)*dx + (bottom - y)*dy) / length2
                t = min(1, max(0, t))
                gap = min(gap, hypot(edge - x - t*dx, bottom - y - t*dy))
    return gap


def outlines(font, name, weights=None):
    if weights is None:
        weights = WEIGHTS
    glyf = font["glyf"]
    base, controls = glyf._getCoordinatesAndControls(name, font["hmtx"].metrics)
    regions = font["gvar"].variations[name]
    for region in regions:
        region.calcInferredDeltas(base, controls.endPts)
    ends = controls.endPts
    rings = [slice(i+1, j+1) for i, j in zip([-1] + list(ends), ends)]
    flags = [[flag & 1 for flag in controls.flags[ring]] for ring in rings]
    for weight in weights:
        points = base.copy()
        for region in regions:
            factor = supportScalar({"wght": (weight - 300) / 600}, region.axes)
            if factor:
                for i, (dx, dy) in enumerate(region.coordinates):
                    x, y = points[i]
                    points[i] = x + dx*factor, y + dy*factor
        paths = [flatten(list(points[r]), f) for r, f in zip(rings, flags)]
        yield weight, points[-3][0] - points[-4][0], paths


def jamo(cp):
    initial, offset = divmod(cp - 0xAC00, 588)
    medial, final = divmod(offset, 28)
    return INITIAL[initial], MEDIAL[medial], FINAL[final]


def final_edge(tail, final):
    if final == "ㄹ":
        # The foot extends farther than the upper horizontal.
        return max((bounds([p]) for p in tail), key=lambda b: b[3])[2]
    if final in "ㅈㅊ":
        # The diagonal tips extend past the bar that lines up with the upright.
        return max((bounds([p]) for p in tail), key=lambda b: b[2] - b[0])[2]
    return bounds(tail)[2]


def medial_layout(vowel):
    stems = 2 if vowel in "ㅛㅠ" else int(vowel in "ㅗㅜㅘㅙㅚㅝㅞㅟ")
    uprights = 0 if vowel in "ㅗㅛㅜㅠㅡ" else 1 + int(vowel in "ㅐㅒㅔㅖㅙㅞ")
    arms = 2 if vowel in "ㅑㅒㅕㅖ" else int(vowel in "ㅏㅐㅓㅔㅘㅙㅝㅞ")
    return stems, uprights, arms


def medial_measurements(vowel, final, feet, side, cross, tail):
    """Return each comparison group, measured length and tolerance in font units."""
    # Measure from the outside of the bar, excluding the buried part.
    # Allow 0.025 em for new combinations such as ㅙ above a tall cluster.
    for _, y, _, top in feet:
        family = next(v for v in ("ㅗㅛ", "ㅘㅙㅚ", "ㅜㅠㅟ", "ㅝㅞ") if vowel in v)
        length = cross[1] - y if vowel in "ㅜㅠㅝㅞㅟ" else top - cross[3]
        yield ("short stem", family), length, 25
        if vowel + final in SIDE_JOINS or vowel + final == "ㅠㄴ":
            yield ("stem depth", vowel + final), bounds(tail)[3] - y, 1
    for i, (_, y, _, top) in enumerate(side):
        family = next(v for v in ("ㅏㅑㅓㅕㅣ", "ㅐㅒㅔㅖ", "ㅘㅚㅢㅟㅝ", "ㅙㅞ") if vowel in v)
        yield ("upright", family, i), top - y, 25
        if final == "ㅅ" and len(side) == 1:
            # The upright can descend alongside ㅅ, particularly in 귓.
            group = next(v for v in ("ㅏㅑㅓㅕㅣ", "ㅘㅚㅢ", "ㅟ", "ㅝ") if vowel in v)
            yield ("upright beside ㅅ", group), y - bounds(tail)[3], 15


def check_light_final(cp, weight, upper, side, tail, record):
    """Check left drift in both release and newly composed syllables."""
    _, vowel, final = jamo(cp)
    if side:
        inset = side[-1][2] - final_edge(tail, final)
        column = 2 if len(side) == 2 else int(vowel not in "ㅏㅑㅘ")
        # Straight ends in the release can sit a few units inside the line.
        limit = 8 if final in ALIGNED else LIGHT_INSET[final][column]
        if final in "ㅇㅎ":
            insets = IEUNG_INSETS if final == "ㅇ" else HIEUH_INSETS
            light, regular = next(pair for vowels, pair in insets.items() if vowel in vowels)
            limit = light + (regular-light) * (weight-300) / 100 + .01
        if final == "ㅅ":
            # Keep the apex clear of the inner upright during interpolation.
            if vowel == "ㅞ":
                limit = 20
            elif chr(cp) in "뺏쨋":
                limit = 12 if chr(cp) == "뺏" else 28
    else:
        left, _, right, _ = bounds(upper)
        x, _, end, _ = bounds(tail)
        inset = (left + right - x - end) / 2
        # ㄲ has most of its ink on the right of each component.
        limit = 22 if final == "ㄲ" else 10 if final == "ㄺ" else 8
    if inset > limit:
        record(f"light final {final}", chr(cp), weight, limit - inset)


def layout_models(originals):
    """Match the whole upper assembly independently of the component donors."""
    groups = defaultdict(list)
    for cp in originals:
        lead, vowel, final = jamo(cp)
        groups[lead, vowel, final != "-"].append(cp)

    # Prefer the same vowel and coda class. When the release has no such
    # upper form, match the number and arrangement of the long uprights.
    relatives = {
        "ㅑ": "ㅏㅣ", "ㅒ": "ㅐㅖㅔ", "ㅕ": "ㅓㅣ", "ㅖ": "ㅔㅒㅐ",
        "ㅘ": "ㅚㅝㅟㅢ", "ㅙ": "ㅞㅚㅘ", "ㅚ": "ㅟㅢㅘㅝ",
        "ㅝ": "ㅘㅟㅚㅢ", "ㅞ": "ㅙㅟㅝ", "ㅟ": "ㅢㅚㅝㅘ", "ㅢ": "ㅚㅟㅝㅘ",
        "ㅛ": "ㅗㅜ", "ㅠ": "ㅜㅗ", "ㅡ": "ㅜㅗ",
    }

    def choose(cp, donors):
        if donors[0] == donors[1]:
            return [donors[0]]
        lead, vowel, final = jamo(cp)
        for other in vowel + relatives.get(vowel, ""):
            family = groups.get((lead, other, final != "-"))
            if family:
                # 꼑 has no closed 꼐 in the release, but 껙 has the same
                # final and the same two uprights as the target.
                for candidate in family:
                    if jamo(candidate)[2] == final:
                        return [candidate]
                return family
        raise ValueError(f"No SUITE layout model for {chr(cp)}")

    return choose


def check_top(cp, weight, top, record):
    """Catch high silhouettes even when an entire family rises together."""
    # Leave extra room for stacked horizontal strokes in heavy compounds.
    # The short cap of ㅊ and both long uprights of ㅙ count in 쵁.
    limit = piecewiseLinearMap(weight, {300: 806, 400: 810, 700: 823, 900: 835})
    if top > limit + .01:
        record("high syllable top", chr(cp), weight, limit - top)


def check_ascending_stem(cp, weight, initial, stem, bar, record):
    """Measure both the exposed ㅗ and the white space above its tip."""
    lead, vowel, final = jamo(cp)
    if final == "-" or vowel not in "ㅘㅙㅚ" or lead not in "ㅅㅈㅊㅋ":
        return
    # A ㅜ donor has no stem reaching into the fork of the initial.
    # In particular, 췍 cannot supply the vertical spacing for 쵁.
    ceiling = {"ㅅ": (98, 85, 61, 43), "ㅈ": (78, 68, 50, 40),
               "ㅊ": (65, 57, 43, 37), "ㅋ": (81, 75, 61, 43)}[lead]
    floor = (90, 82, 69, 52)
    if lead == "ㅊ" and vowel == "ㅙ":
        ceiling, floor = (46, 42, 33, 30), (108, 98, 80, 62)
    peaks = (300, 400, 700, 900)
    length = stem[3] - bar[3]
    space = extreme(initial, stem[0], stem[2]) - stem[3]
    if length < piecewiseLinearMap(weight, dict(zip(peaks, floor))) - .01:
        record("short ㅗ under initial", chr(cp), weight, length)
    if space > piecewiseLinearMap(weight, dict(zip(peaks, ceiling))) + .01:
        record("excess space above ㅗ", chr(cp), weight, -space)


def original_medial_ranges(originals, reference, record):
    ranges = {}
    spacing = {}
    for cp in originals:
        lead, vowel, final = jamo(cp)
        stems, uprights, arms = medial_layout(vowel)
        crossbar = vowel in "ㅗㅛㅜㅠㅡ" + COMPOUND
        size = stems + uprights + arms + int(crossbar)
        for weight, paths in reference(cp).items():
            end = len(paths) - FINAL_COUNT[final]
            boxes = [bounds([p]) for p in paths[end-size:end]]
            if weight == WEIGHTS[0]:
                # A few original components store the bars first. Identify
                # verticals by their thin-master widths and retain the order.
                order = sorted(range(size), key=lambda i: boxes[i][2] - boxes[i][0])
                n = stems + uprights
                verticals = sorted(order[:n], key=lambda i: boxes[i][0])
                if crossbar:
                    bar = min(order[n:], key=lambda i: boxes[i][0])
            feet = [boxes[i] for i in verticals[:stems]]
            side = [boxes[i] for i in verticals[stems:]]
            cross = boxes[bar] if crossbar else None
            initial = bounds(paths[:end-size-int(chr(cp) == "껴")])
            check_top(cp, weight, max(initial[3], max(box[3] for box in boxes)), record)
            if vowel in "ㅘㅙㅚ":
                check_ascending_stem(cp, weight, paths[:end-size], feet[0], cross, record)
            spacing[cp, weight] = side[0][0] - initial[2] if side else initial[1] - cross[3]
            tail = paths[end:]
            if tail:
                check_baseline(chr(cp), final, weight, tail, record)
            if tail and weight <= 400:
                check_light_final(cp, weight, paths[:end], side, tail, record)
            if vowel in "ㅓㅔㅕㅖㅝㅞ":
                # Only count the part sticking out of the first upright.
                # A ㅖ on an open ㄴ must not inherit the short arms of ㅍ.
                key = weight, bool(tail), ("left arm", lead, vowel)
                length = min(side[0][0] - boxes[i][0] for i in order[n:]
                             if not crossbar or i != bar)
                ranges[key] = min(ranges.get(key, length), length)
            for role, length, _ in medial_measurements(vowel, final, feet, side, cross, tail):
                key = weight, bool(tail), role
                low, high = ranges.get(key, (length, length))
                ranges[key] = min(low, length), max(high, length)
    return ranges, spacing


def initial_strokes(lead, paths):
    """Measure the stems, excluding bars and the flared ends of curves."""
    if lead == "ㅉ":
        paths = [paths[0], paths[2]]  # one leg from each pair
    else:
        paths = paths[:1 if lead in "ㅈㅊ" else 2]
    widths = []
    for path in paths:
        # In stacked ㄸ the top bar and the upright share a contour.
        edge = min if lead == "ㄸ" else max
        level = edge(y for _, y in path)
        xs = [x for x, y in path if y == level]
        widths.append((min(xs), max(xs) - min(xs)))
    return [width for _, width in sorted(widths)]


def inspect(font, name, cp, donors, reference, record, ranges, spacing, models):
    lead, vowel, final = jamo(cp)
    crossbar = vowel in "ㅗㅛㅜㅠㅡ" + COMPOUND
    descending = vowel in "ㅜㅠㅝㅞㅟ"
    stems, uprights, arms = medial_layout(vowel)
    medial_count = int(crossbar) + stems + uprights + arms
    joined = set()
    same_pair = donors[0] == donors[1]
    # In these ㅒ designs the two uprights follow the same ㅐ as the
    # initial. Only the two connecting arms come from the ㅒ donor.
    sister = (lead in "ㅆㅉㅊ" and vowel == "ㅒ" and final != "-"
              and jamo(donors[0])[1] == "ㅐ")
    count = FINAL_COUNT[final]
    if same_pair or sister:
        source_pair = reference(donors[0])
        last = FINAL_COUNT[jamo(donors[0])[2]]
    if final in PAIRS + "ㄲ":
        original_tail = reference(donors[2])
    # Compare the assembled stroke with its unscaled model. For ㅈ·ㅉ·ㅊ
    # this includes the intended change from straight legs to arcs.
    compare = {"ㄲ": "ㅖ", "ㄸ": "ㅕㅖㅘㅞㅠ", "ㅍ": "ㅙㅞ",
               "ㅈ": "ㅖㅗ", "ㅉ": "ㅖㅙㅞ", "ㅊ": "ㅗ"}
    stroke_model = reference(donors[0]) if vowel in compare.get(lead, "") else None

    for weight, width, paths in outlines(font, name):
        def check(label, gap, minimum=15):
            if gap < minimum:
                record(label, chr(cp), weight, gap)

        def channel(label, gap, allowed):
            # SUITE deliberately connects some consecutive jamo. A join in
            # Light must stay connected throughout the weight range.
            if weight == 300 and allowed and gap <= 0:
                joined.add(label)
            if label in joined:
                check(label + " join", -gap, 2)
            else:
                check(label, gap)

        def upper(label, gap, original_gap):
            # Keep contacts belonging to the very same initial + medial
            # design, including joins that only appear towards Heavy.
            if same_pair:
                check(label, gap, min(15, original_gap - 2))
            else:
                check(label, gap)

        end = len(paths) - count
        start = end - medial_count
        initial, medial, tail = paths[:start], paths[start:end], paths[end:]
        assert initial and all(len(p) == 5 for p in medial), name
        if stroke_model:
            actual = initial_strokes(lead, initial)
            expected = initial_strokes(lead, stroke_model[weight])
            for a, b in zip(actual, expected, strict=True):
                check("initial stroke vs donor", -abs(a-b), -1.01)
        boxes = [bounds([line]) for line in medial]
        feet = boxes[:stems]
        side = boxes[stems:stems+uprights]
        bars = boxes[stems+uprights:]
        cross = None
        if crossbar:
            cross = min(bars, key=lambda b: b[0])
            bars.remove(cross)
        measurements = medial_measurements(vowel, final, feet, side, cross, tail)
        if vowel in "ㅘㅙㅚ":
            check_ascending_stem(cp, weight, initial, feet[0], cross, record)
        for role, length, tolerance in measurements:
            low, high = ranges[weight, bool(tail), role]
            check(f"{role[0]} vs originals", min(length-low, high-length), -tolerance)
        x, y, right, top = bounds(paths)
        minimum_bearing = 4
        if same_pair or sister:
            source = source_pair[weight]
            stop = len(source) - last
            split = stop - medial_count + int(sister)
            original_initial = source[:split]
            original_left = bounds(original_initial)
            minimum_bearing = min(4, original_left[0]-1)
            original_boxes = [bounds([line]) for line in source[split:stop]]
        # Equal master edges can interpolate just beyond the limit,
        # e.g. the 4-unit left bearing in 쪷 at wght 760.
        check("left bearing", round(x, 8), minimum_bearing)
        check("right bearing", round(width-right, 8), 4)
        check("lower extent", round(y+140, 8), 0)
        check_top(cp, weight, top, record)
        left_ink = bounds(initial)
        # Minimum clearances alone cannot detect an initial too far from
        # its vowel. Measure to the upright, even if an arm joins the ink.
        gap = side[0][0] - left_ink[2] if side else left_ink[1] - cross[3]
        model_gap = median(spacing[model, weight] for model in models)
        if not side or vowel in COMPOUND:
            allowance = 35  # short vowel strokes and stacked finals
        elif vowel == "ㅖ" and lead in "ㅈㅉ":
            # Two arms must fit between the cap and the curved leg.
            # check_e_ye_arms checks how much of each remains visible.
            allowance = 65 if lead == "ㅈ" else 45
        elif lead + vowel == "ㄲㅖ":
            allowance = 2
        else:
            allowance = 15 if jamo(models[0])[1] == vowel else 25
        check("initial/medial spacing vs model", model_gap - gap, -allowance - .01)
        if chr(cp) in ("갂", "갌"):
            # The two gieok designs have different bends as well as different heights.
            model = reference(ord("각" if chr(cp) == "갂" else "갋"))[weight]
            check("gieok shape", int(initial == model[:start]), 1)
        if side:
            gap = side[0][0] - left_ink[2]
            expected = original_boxes[stems][0] - original_left[2] if same_pair or sister else 15
            if sister or (same_pair and lead == "ㅆ" and vowel == "ㅖ" and tail):
                check("upright spacing vs donor", -abs(gap - expected), -1)
            else:
                upper("upright", gap, expected)
            if lead == "ㅆ" and vowel == "ㅙ" and tail:
                check("ㅆ below near ㅙ upright", side[0][3] - left_ink[3], 0)
            if len(side) == 2:
                check("paired uprights", side[1][0] - side[0][2])
        if crossbar:
            gap = left_ink[1] - cross[3]
            if chr(cp) == "퐤":
                # Match the lower edge of ㅍ in 퐈 even though ㅙ needs
                # a narrower initial to accommodate the second upright.
                model = reference(ord("퐈"))[weight]
                check("퐤 vs 퐈 lower bar", -abs(left_ink[1] - bounds(model[:-4])[1]), -1)
            if tail and vowel == "ㅞ" and lead in "ㄸㅍ":
                # The nearest double-upright donor can have an ascending ㅗ.
                # Compare the space above ㅜ with a flat-bottomed ㄷ instead.
                model = reference(ord("뒙"))[weight][:-FINAL_COUNT["ㅂ"]]
                bottom = bounds(model[:-medial_count])[1]
                bar = min((bounds([p]) for p in model[-medial_count:]), key=lambda b: b[0])
                check("ㅞ crossbar vs 뒙", gap - (bottom - bar[3]), -1)
            if lead in "ㄹㅌ":
                # The vertical stem ends inside the bottom horizontal.
                # Ignore that hidden edge when measuring the three counters.
                edges = sorted({y for p in initial for _, y in p}, reverse=True)
                assert len(edges) == 7, (chr(cp), weight, edges)
                _, a, b, c, d, _, _ = edges
                spaces = (a - b, c - d, gap)
                # Keep the two openings and the space above ㅜ/ㅠ readable
                # even when a tall final leaves very little vertical room.
                if final in {
                    "ㄹㅝ": "ㄱㄲㄳㄵㄶㄷㄹㄺㄻㄼㄽㄾㄿㅀㅂㅄㅅㅈㅊㅋㅌㅍㅎ",
                    "ㅌㅝ": "ㄳㄵㄶㄹㄺㄻㄼㄽㄾㄿㅀㅂㅄㅇㅈㅊㅌㅍㅎ",
                    "ㅌㅞ": "ㅌ", "ㅌㅜ": "ㄿㅀㅎ", "ㅌㅠ": "ㄿㅀ",
                }.get(lead + vowel, ""):
                    check("ㄹ/ㅌ above descending vowel", min(spaces), 22 - .01)
                # Interpolated differences of exactly one unit can acquire
                # floating-point noise when subtracting the Y coordinates.
                check("ㄹ/ㅌ horizontal spacing", round(min(spaces) - max(spaces), 8), -1)
            if same_pair:
                original_cross = min(original_boxes[stems+uprights:], key=lambda b: b[0])
                upper("crossbar", gap, original_left[1] - original_cross[3])
                if lead == "ㄷ" and vowel == "ㅞ" and tail:
                    assert chr(donors[0]) in "뒙뒝"
                    distance = original_left[1] - original_cross[3]
                    check("ㄷ/ㅞ spacing vs donor", -abs(gap - distance), -1)
                    if chr(cp) == "뒉":
                        assert chr(donors[0]) == "뒙"
                        assert paths[:end] == source[:stop], (chr(cp), weight)
            else:
                channel("crossbar", gap, lead in "ㄱㄲㅋ" and vowel in "ㅜㅠㅡㅝㅞㅟㅢ")
            if side:
                check("crossbar end", side[0][0] - cross[2])
            if chr(cp) == "뽸":
                # Like 봬, project both ends of ㅗ beyond the initial.
                # The wider ㅃ leaves less room at the left in Heavy.
                sample = reference(ord("봬"))[weight]
                body = bounds(sample[:-medial_count])
                bar = min((bounds([p]) for p in sample[-medial_count:]), key=lambda b: b[0])
                left, right = left_ink[0] - cross[0], cross[2] - left_ink[2]
                check("뽸 balanced ends", -abs(left - right), -1)
                check("뽸 overhang vs 봬", min(left - body[0] + bar[0], right - bar[2] + body[2]), -11)
                check("뽸 ㅗ projection", min(left, right), 9)
                check("뽸 ㅗ center", -abs(feet[0][0] + feet[0][2] - cross[0] - cross[2]), -2)
        for i, (x, y, right, top) in enumerate(feet):
            if descending:
                check("descending stem", cross[1] - y, 36)
                if chr(cp) == "뀡":
                    # Like 귕, the short stem clears the curve of ㅇ in
                    # Light and meets it as the weight increases.
                    model = reference(ord("귕"))[weight]
                    split = len(model) - count - medial_count
                    model_top = bounds(model[:split])[3]
                    model_base = bounds([model[-count-1]])[1]
                    mx, my, mr, _ = bounds([model[split]])
                    check("뀡 vs 귕", -max(abs(left_ink[3] - model_top),
                                           abs(cross[1] - model_base)), -1)
                    length = cross[1] - y
                    check("뀡 stem length vs 귕", -abs(length - (model_base - my)), -1)
                    peer = reference(ord("뀝"))[weight]
                    stem = peer[-FINAL_COUNT["ㅂ"] - medial_count]
                    check("뀡 stem position vs 뀝", -abs(right - bounds([stem])[2]), -1)
                    gap = stem_ring_gap(tail, x, y, right)
                    expected = stem_ring_gap(model[-count:], mx, my, mr)
                    check("뀡 ㅜ/ㅇ vs 귕", -abs(gap - expected), -10)
                    if extreme(model[-count:], mx, mr, 0, -1) - my > 10:
                        check("뀡 ㅜ/ㅇ join", extreme(tail, x, right, 0, -1) - y, 2)
                    continue
                if tail:
                    if vowel + final in SIDE_JOINS:
                        # Depth is checked across the axis. Contact depends
                        # on when the side of the final reaches the stem.
                        if weight <= 400 or weight == 900:
                            gap = y - extreme(tail, x, right, 0, -1)
                            if weight <= 400:
                                check("open final in Light/Regular", gap)
                            else:
                                check("side join in Heavy", -gap, 2)
                        continue
                    gap = y - extreme(tail, x-15, right+15, 0, -1)
                    # As in 국, 굵, 굶 and 륭, these stems meet the
                    # upper stroke. A gap between two finals can sit below
                    # the middle of the stem, so check the depth too.
                    connects = (vowel in "ㅜㅠㅟ" and final in "ㄱㄷㄹㅁㅋㅌㅍㅇㄲㄺㄻㄼㄾ"
                                or vowel == "ㅜ" and final == "ㅀ")
                    if connects:
                        depth = bounds(tail)[3] - y
                        check("join depth", depth, 3)
                        check("excess depth", (110 if final == "ㅇ" else 60) - depth, 0)
                    else:
                        check(f"stem {i}/final", gap)
            else:
                check("ascending stem", top - cross[3], 36)
                gap = extreme(initial, x, right) - top
                label = f"initial/stem {i}"
                if same_pair:
                    old = original_boxes[i]
                    if vowel == "ㅛ" and lead in "ㅊㄲ" and tail:
                        check("ㅛ length vs donor", top - cross[3], old[3] - original_cross[3] - 1)
                    upper(label, gap, extreme(original_initial, old[0], old[2]) - old[3])
                    continue
                channel(label, gap, lead in "ㄴㄷㄸㄹㅁㅂㅃㅆㅇㅉㅌㅍㅎ")
                if label not in joined:
                    check(label + " corners", extreme(initial, x-15, right+15) - top)
        if len(bars) == 2:
            check("paired arms", max(b[1] for b in bars) - min(b[3] for b in bars))
        if vowel in "ㅓㅔㅕㅖㅝㅞ":
            key = weight, bool(tail), ("left arm", lead, vowel)
            minimum = ranges.get(key)
            if minimum is not None:
                for x, _, _, _ in bars:
                    check("arm length vs same initial", side[0][0] - x - minimum, -25)
        for i, (x, y, right, top) in enumerate(bars):
            if vowel in "ㅝㅞ":
                check("crossbar/arm", cross[1] - top)
                check("stem/arm", x - feet[0][2])
                check("upright extension", y - side[0][1], 13)
            if vowel in "ㅓㅔㅕㅖ":
                label = f"initial/arm {i}"
                gap = x - extreme(initial, y, top, 1, -1)
                if tail and not same_pair and lead + vowel in ("ㄸㅖ", "ㄷㅖ", "ㄸㅕ"):
                    # At the width of 떽 the corners can touch above Bold.
                    # Keep both arms visible and clear of the inner wall.
                    double = lead + vowel == "ㄸㅖ"
                    hidden = covered_arm_fraction(initial, x, y, side[0][0], top)
                    check(label + " visible", 1 - hidden, .85 if double else .97)
                    check(label + " penetration", gap, -40 if double else -22)
                    wall = bounds([initial[1 if lead == "ㄸ" else 0]])[2]
                    check(label + " counter", x - wall, 15)
                    continue
                if vowel == "ㅖ" and lead == "ㄸ" and i == 1:
                    # The lower bar of the second ㄷ comes closest
                    # between Bold and Heavy. Keep its corner clear.
                    check(label, gap, 6)
                    check(label + " corners", x - extreme(initial, y-15, top+15, 1, -1), 5)
                    continue
                if vowel == "ㅖ" and lead in "ㅈㅌ" and i == 0:
                    check(label, gap, 8)
                    continue
                if (lead + vowel in ("ㅉㅔ", "ㅉㅖ", "ㅈㅖ", "ㅊㅖ", "ㅆㅖ", "ㅅㅖ", "ㅌㅖ")
                        or (vowel == "ㅕ" and lead in "ㅆㅈㅉㅊ")):
                    # A curved tip can touch the arm without obscuring it.
                    # The single upright of ㅕ leaves room for a longer
                    # arm than ㅖ. Cap both penetration and hidden area.
                    if vowel == "ㅕ":
                        depth, visible = (52 if i else 12), .86
                    elif lead in "ㅅㅆ":
                        depth, visible = (45 if i else 0), .90
                    elif lead == "ㅌ":
                        depth, visible = 12, .98
                    elif lead == "ㅈ":
                        # Only the lower corner can meet the wider leg.
                        depth, visible = 15, .95
                    elif lead == "ㅊ":
                        # A corner of the curved leg can reach farther
                        # into the lower arm than the flat cap above.
                        depth, visible = (40 if i else 20), .92
                    elif vowel == "ㅖ":
                        depth, visible = (29 if i else 18), .92
                    else:
                        depth, visible = (27 if i else 18), .92
                    check(label, gap, -depth)
                    if gap < 0:
                        covered = covered_arm_fraction(initial, x, y, side[0][0], top)
                        check("visible arm beside " + lead, 1 - covered, visible)
                    continue
                if same_pair:
                    old = original_boxes[uprights+i]
                    upper(label, gap, old[0] - extreme(original_initial, old[1], old[3], 1, -1))
                    continue
                channel(label, gap, lead in "ㄲㅁㅂㅃㅋ")
                if label not in joined:
                    check(label + " corners", x - extreme(initial, y-15, top+15, 1, -1))
        if not tail:
            continue
        check_baseline(chr(cp), final, weight, tail, record)
        if weight <= 400:
            check_light_final(cp, weight, paths[:end], side, tail, record)
        check("initial/final", vertical_gap(tail, initial))
        for x, y, right, top in boxes[stems:]:
            check("medial/final", y - extreme(tail, x-15, right+15, 0, -1))
        if vowel in "ㅗㅛㅡ" and final in "ㅎㄶ":
            # An aligned baseline alone cannot detect a flattened final.
            # These reference gaps are also checked against SUITE 2.040.
            model = reference(ord("좋" if final == "ㅎ" else "쬲"))[weight]
            expected = bounds([model[-count-1]])[1] - bounds(model[-count:])[3]
            gap = cross[1] - bounds(tail)[3]
            check("space above ㅎ vs release", expected - gap, -16)
        # For ㄹ/ㅌ initials verify.py checks all four spaces together.
        # Only measure ink directly under the bar in compound vowels.
        if vowel in "ㅗㅛㅡㅘㅙㅚㅢ" and lead not in "ㄹㅌ" and final in BAR_MINIMUM:
            gap = cross[1] - extreme(tail, cross[0], cross[2], 0, -1)
            minimum = piecewiseLinearMap(weight, BAR_MINIMUM[final])
            if final in "ㄳㄽ":
                # In 왌 the tip of ㅅ crosses the end of the medial around
                # wght 570. Track the left bar and the pointed tip separately.
                check("bar above ㅅ in cluster", gap,
                      piecewiseLinearMap(weight, {300: 50, 400: 46, 700: 36, 900: 22}) - 1)
                left = tail[:-FINAL_COUNT["ㅅ"]]
                gap = cross[1] - extreme(left, cross[0], cross[2], 0, -1)
            if final == "ㅈ" and vowel in "ㅗㅛㅡ":
                match = vowel == "ㅛ" and lead in "ㅅㅆㅈㅉㅊ"
                model = reference(ord("좆" if match else "뜾"))[weight]
                minimum = bounds([model[-count-1]])[1] - bounds(model[-count:])[3]
                if match:
                    check("ㅛ/ㅈ vs 좆", -abs(gap - minimum), -1)
                    # Keep the original optical overshoot of the curved feet.
                    bottom = bounds(tail)[1] - bounds(model[-count:])[1]
                    check("ㅈ baseline vs 좆", -abs(bottom), -6.01)
            check("horizontal medial/final", gap, minimum - 1)
        if chr(cp) == "긕":
            model = reference(ord("긜"))[weight]
            count_l = FINAL_COUNT["ㄹ"]
            model_gap = bounds([model[-count_l-1]])[1] - bounds(model[-count_l:])[3]
            check("긕 vs 긜", cross[1] - bounds(tail)[3] - model_gap, 5)
        if side:
            offset = side[-1][2] - final_edge(tail, final)
            lo, hi = (-1, 1) if final in ALIGNED else OPTICAL_LIMITS[final]
            check(f"final alignment {final}", min(offset - lo, hi - offset), 0)
            if final == "ㅇ" and weight <= 400:
                insets = []
                for sample in LIGHT_IEUNG[vowel]:
                    model = reference(ord(sample))[weight]
                    upright = model[-count - arms - int(crossbar) - 1]
                    insets.append(bounds([upright])[2] - bounds(model[-count:])[2])
                target = sum(insets) / len(insets)
                check("light ㅇ inset", -abs(offset - target), -8)
            if chr(cp) == "쪛":
                model = reference(ord("빛"))[weight]
                model_edge = final_edge(model[-count:], final)
                inset = bounds([model[-count-1]])[2] - model_edge
                check("ㅊ bar vs 빛", -abs(offset - inset), -1)
        else:
            x, _, right, _ = bounds(tail)
            allowance = 40 if final in PAIRS + "ㄲ" else 18
            check("final centering", -abs((x + right - width) / 2), -allowance)
        if final in PAIRS + "ㄲ":
            # A fixed minimum would erase the closing of ㄳ, ㄵ, ㄶ,
            # ㄽ and ㅄ in Heavy. Compare horizontal extents relative to
            # their source instead. Vertical fitting is independent.
            old = original_tail[weight][-count:]
            dx = bounds(tail)[0] - bounds(old)[0]
            for path, source in zip(tail, old, strict=True):
                for a, b in zip(bounds([path])[::2], bounds([source])[::2]):
                    check("final spacing", -abs(a - b - dx), -1.1)


def main(project):
    original = TTFont(HERE / "suifite/upstream/SUITE-2.040.ttf")
    font = TTFont(HERE / "build/Suifite-Hangul.ttf")
    cmap = original.getBestCmap()
    issues = Counter()
    examples = {}
    count = compound = 0

    def record(label, ch, weight, gap):
        issues[label] += 1
        examples[label] = min(examples.get(label, (float("inf"),)), (round(gap, 2), ch, weight))

    @lru_cache(maxsize=240)
    def reference(cp):
        name = cmap[cp]
        assert original["glyf"][name].numberOfContours, chr(cp)
        # verify.py compares these contours with the release. The rebuilt
        # font also keeps the component order needed to separate the jamo.
        return {w: paths for w, _, paths in outlines(font, name)}

    notes = {int(g.unicode, 16): str(g.note) for g in project.glyphs
             if g.unicode and "신규 조합" in set(map(str, g.tags))}
    originals = [cp for cp in range(0xAC00, 0xD7A4)
                 if original["glyf"][cmap[cp]].numberOfContours]
    assert len(originals) == 2668
    ranges, spacing = original_medial_ranges(originals, reference, record)
    choose = layout_models(originals)
    for cp in range(0xAC00, 0xD7A4):
        name = cmap[cp]
        if original["glyf"][name].numberOfContours:
            continue
        count += 1
        _, vowel, final = jamo(cp)
        compound += vowel in COMPOUND and final in PAIRS
        donors = tuple(map(ord, re.findall(r"(?:초성|중성|종성) ([가-힣])", notes[cp])))
        assert len(donors) == (2 if final == "-" else 3), chr(cp)
        assert all(jamo(d)[i] == jamo(cp)[i] for i, d in enumerate(donors)), chr(cp)
        inspect(font, name, cp, donors, reference, record, ranges, spacing, choose(cp, donors))
    print(f"Checked {count} syllables at {len(WEIGHTS)} weights, "
          f"including {compound} with compound vowels and final clusters.")
    assert count == 8504
    print(f"Checked upper edges for {len(originals) + count} syllables at {len(WEIGHTS)} weights.")
    print(f"Checked light final alignment for {19 * 21 * (len(FINAL) - 1)} syllables "
          f"across {len(FINAL) - 1} finals, including the release designs.")
    print(f"Checked lower edges for 27 finals × 399 syllables at {len(WEIGHTS)} weights.")
    if issues:
        for label, n in issues.most_common():
            value, ch, weight = examples[label]
            print(f"{label}: {n} failures, worst {ch} at {weight} ({value})")
        raise AssertionError("Hangul spacing check failed")


if __name__ == "__main__":
    main(globals()["Font"])
