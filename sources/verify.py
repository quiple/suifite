"""Compare the original designs and validate all 11,172 Hangul syllables."""

import csv
import sys
from math import cos, hypot, radians
from pathlib import Path
from statistics import median

from fontTools.ttLib import TTFont
from fontTools.varLib.varStore import VarStoreInstancer

HERE = Path(__file__).resolve().parent
# glyphs run does not always add the script directory to the import path.
sys.path.insert(0, str(HERE))
from clearance import (ALIGNED, COMPOUND, FINAL, FINAL_COUNT, PAIRS, bounds,
                       covered_arm_fraction, extreme, final_edge, jamo, medial_layout, outlines)

REFERENCE = HERE / "suifite/upstream/SUITE-2.040.ttf"
BUILD = HERE / "build/Suifite-Hangul.ttf"


def final_offsets(cmap, generated):
    """Permitted X translations of release finals, in font units."""
    offsets = {}
    with (HERE / "final-offsets.csv").open(encoding="utf-8", newline="") as file:
        rows = csv.reader(file)
        assert next(rows) == ["glyph", "x300", "x400", "x700", "x900"]
        for char, *values in rows:
            cp = ord(char)
            assert 0xAC00 <= cp <= 0xD7A3 and (cp - 0xAC00) % 28, char
            name = cmap[cp]
            assert name not in generated and name not in offsets, char
            shifts = tuple(map(int, values))
            # A widening vowel can reverse the direction of the correction.
            assert len(shifts) == 4 and any(shifts), char
            assert max(map(abs, shifts)) <= 50, (char, shifts)
            offsets[name] = FINAL_COUNT[jamo(cp)[2]], shifts
    return offsets


# Number of branches, including the two inner diagonals sharing one
# contour in a double consonant. ㄵ has both legs in a single contour.
BRANCHES = {"ㅅ": 2, "ㅆ": 4, "ㅈ": 2, "ㅉ": 4, "ㅊ": 2,
            "ㄳ": 2, "ㄵ": 2, "ㄽ": 2, "ㅄ": 2, "㈜": 2}

# In the decomposed final, the crossbar is always contour 2. In ㄶ and
# ㅀ the tick follows one or more contours of the left-hand consonant.
FINAL_TICK = {"ㅊ": 3, "ㅎ": 3, "ㄶ": 5, "ㅀ": 4}


def restyled(cp):
    if 0xAC00 <= cp <= 0xD7A3:
        lead, _, final = jamo(cp)
        return BRANCHES.get(lead, 0) + BRANCHES.get(final, 0)
    return BRANCHES.get(chr(cp), 0)


def masters(point):
    (x, y), *deltas = point
    return [(x, y)] + [(x + dx, y + dy) for dx, dy in deltas]


# Each side follows three equal angular steps along an arc. Narrow or
# wide forms scale the X and Y radii independently, using a sweep of
# 46 to 81 degrees before scaling. The tangent recurrence survives any
# linear scaling, including the layout of a component in a syllable.
ARC_MIN = 2 * cos(radians(81 / 3))
ARC_MAX = 2 * cos(radians(46 / 3))


def check_arc(edges):
    # At the four knots v[i-1] + v[i+1] = 2*cos(step)*v[i].
    # At the implied on-curves the midpoint halves the handle.
    tangents = [(n*x, n*y) for n, (x, y) in zip((2, 1, 1, 2), edges, strict=True)]
    equations = [(a+c, b) for axis in zip(*tangents, strict=True)
                 for a, b, c in zip(axis, axis[1:], axis[2:])]
    factor = sum(t*b for t, b in equations) / sum(b*b for _, b in equations)
    factor = min(ARC_MAX, max(ARC_MIN, factor))
    # Each equation combines differences of several rounded coordinates.
    assert all(abs(t - factor*b) <= 7 for t, b in equations), tangents


def check_tangents(contour, bar_bottom=None):
    # Each leg uses three successive off-curves, as in the ㄱ of 가.
    # The implied on-curves share a tangent, and the first handle stays
    # on the stem's vertical throughout the weight axis.
    def turn(a, b):
        return a[1] * b[0] - a[0] * b[1]

    n = len(contour)
    spans = 0
    lows = [min(y for _, y in peak)
            for peak in zip(*(masters(pt) for _, pt in contour), strict=True)]
    for i, (on, _) in enumerate(contour):
        if not on or contour[(i + 1) % n][0]:
            continue
        points = [contour[(i + j) % n] for j in range(5)]
        assert [flag for flag, _ in points] == [1, 0, 0, 0, 1]
        # Measure the exposed and overlapping portions of the stem.
        first, last = points[0][1][0], points[-1][1][0]
        j, step = (i, -1) if first[1] > last[1] else (i+4, 1)
        cap = []
        while contour[j % n][0]:
            cap.append(masters(contour[j % n][1]))
            j += step
        assert len(cap) >= 2
        for m, (edge, low) in enumerate(zip(zip(*cap, strict=True), lows, strict=True)):
            top = max(y for _, y in edge)
            assert top > max(edge[0][1], edge[-1][1]), edge
            start = min(edge[0][1], edge[-1][1])
            if bar_bottom and start >= bar_bottom[m]:
                # A wide ㅈ or ㅊ hides the straight segment inside the bar.
                # The two handles must still have distinct starting nodes.
                assert top - max(edge[0][1], edge[-1][1]) >= 2, edge
            else:
                assert .08 <= (top - start) / (top - low) <= .5, (edge, low)
        previous = None
        for curve in zip(*(masters(pt) for _, pt in points), strict=True):
            if curve[0][1] < curve[-1][1]:
                curve = curve[::-1]
            xs, ys = zip(*curve)
            assert xs[0] == xs[1], xs
            assert list(ys) == sorted(ys, reverse=True), ys
            assert list(xs) == sorted(xs, reverse=xs[0] > xs[-1]), xs
            sign = 1 if xs[-1] > xs[0] else -1
            edges = [(sign * (u - x), y - v) for (x, y), (u, v) in zip(curve, curve[1:])]
            check_arc(edges)
            # The two inner edges meet at implied midpoints. At each
            # join, both quadratics have the same speed, so comparing
            # their cross products compares curvature directly.
            a, b, c, d = edges
            bends = 2*turn(a, b), turn(b, c), 2*turn(c, d)
            # Rounding a handle by a unit changes these products in
            # proportion to the lengths of the neighbouring vectors.
            rounding = 2 * sum(dx + dy for dx, dy in edges)
            assert min(bends) > 0 and max(bends) <= 1.3*min(bends) + rounding, curve
            for j in range(3):
                assert turn(edges[j], edges[j+1]) >= 0, curve
                if previous:
                    # The turn is quadratic between consecutive masters.
                    # Nonnegative endpoint and mixed terms rule out an
                    # unintended reverse bend anywhere inside the interval.
                    mixed = turn(previous[j], edges[j+1]) + turn(edges[j], previous[j+1])
                    assert mixed >= 0, curve
            previous = edges
        spans += 1
    return spans


def midpoint(a, b):
    return tuple((x+y)/2 for x, y in zip(a, b))


def sample_arc(path, t):
    start, a, b, c, end = path
    left, right = midpoint(a, b), midpoint(b, c)
    index = min(2, int(3*t))
    u = t*3 - index
    p, q, r = ((start, a, left), (left, b, right), (right, c, end))[index]
    point = tuple((1-u)**2*x + 2*(1-u)*u*y + u*u*z for x, y, z in zip(p, q, r))
    tangent = tuple((1-u)*(y-x) + u*(z-y) for x, y, z in zip(p, q, r))
    return point, tangent


def arc_crossing(path, axis, value):
    """Intersect a descending left-hand arc with a horizontal or vertical line."""
    lo, hi = 0, 1
    for _ in range(16):
        mid = (lo + hi) / 2
        point, _ = sample_arc(path, mid)
        if point[axis] > value:
            lo = mid
        else:
            hi = mid
    return point[1-axis]


def check_junction(curves, bar, master, name):
    """Wide ㅈ and ㅊ should flare from the bar without a visible vertical neck."""
    outer, inner, _, right = curves
    left, bottom, end, top = bar
    stem = right[0][0] - outer[0][0]
    depth = bottom - inner[-1][1]
    width = right[-1][0] - outer[-1][0]
    assert left < outer[0][0] < right[0][0] < end and inner[0][1] < top, name
    if width < 2 * depth:
        return
    assert outer[0][1] >= bottom, (name, master, bottom)
    center = (outer[0][0] + right[0][0]) / 2
    flare = 2 * (center - arc_crossing(outer, 1, bottom)) / stem
    opening = (bottom - arc_crossing(inner, 0, center)) / depth
    assert 1 <= flare <= 1.30 and .30 <= opening <= .55, (name, master, flare, opening)
    if master == 3:
        assert flare >= 1.10, (name, master, flare)


def stroke_profile(outer, inner):
    """Measure thickness across the mean normal of two quadratic splines."""
    for t in (.2, .3, .4, .5, .6, 1):
        (x, y), (dx, dy) = sample_arc(outer, t)
        (u, v), (du, dv) = sample_arc(inner, t)
        yield abs((dx+du)*(v-y) - (dy+dv)*(u-x)) / hypot(dx+du, dy+dv)


def check_branches(key, rings, name, initial=False):
    """Check the forks and joints, allowing independent reaches in ㅆ·ㅉ initials."""
    independent = initial and key in "ㅆㅉ"
    double = key in "ㅆㅉ"
    boxes, arcs = [], []
    for path in rings:
        if all(on for on, _ in path):
            if len(path) == 4:
                boxes.append([masters(p) for _, p in path])
            continue
        for i, (on, _) in enumerate(path):
            if not on or path[(i+1) % len(path)][0]:
                continue
            arc = [masters(path[(i+j) % len(path)][1]) for j in range(5)]
            if arc[0][0][1] < arc[-1][0][1]:
                arc.reverse()
            arcs.append(arc)

    bar_bottom = None
    if key in "ㅈㅉㅊ":
        bar_bottom = [min(p[m][1] for box in boxes for p in box) for m in range(4)]
    counts = [check_tangents(path, bar_bottom) for path in rings]
    assert sum(counts) == 2 * BRANCHES[key], name
    if double:
        assert [n for n in counts if n] == [2, 2, 2, 2], name

    # Sort by the stem first. The two inner feet deliberately overlap,
    # so sorting all the tips together would pair different consonants.
    arcs.sort(key=lambda arc: arc[0][0][0])
    pairs = [sorted(arcs[i:i+4], key=lambda arc: arc[-1][0][0])
             for i in range(0, len(arcs), 4)]
    for m in range(4):
        groups = [[[p[m] for p in arc] for arc in group] for group in pairs]
        axes = []
        for curves in groups:
            outer, inner, reflected_inner, reflected_outer = curves
            assert outer[0][0] == reflected_inner[0][0], name
            assert inner[0][0] == reflected_outer[0][0], name
            # The inner edge starts curving earlier, opening the fork.
            assert inner[0][1] > outer[0][1], (name, m, curves)
            if key in "ㅅㅆ":
                # In the absence of a bar, retain a short visible upright.
                # The two units in a wide ㅆ need slightly more straight stem.
                top = max(masters(p)[m][1] for ring in rings for on, p in ring if on)
                height = top - inner[-1][1]
                width = reflected_outer[-1][0] - outer[-1][0]
                wide, limit = (1.08, .15) if double else (1.6, .12)
                if width >= wide * height:
                    assert .08 <= (top - outer[0][1]) / height <= limit, (name, m)
                if not double and m >= 2:
                    # The two near-horizontal feet should be lighter than
                    # the upright, including when the vowel narrows the ㅅ.
                    stem = inner[0][0] - outer[0][0]
                    for a, b in ((outer, inner), (reflected_outer, reflected_inner)):
                        terminal = list(stroke_profile(a, b))[-1]
                        assert .78 * stem <= terminal <= stem, (name, m, terminal, stem)
                if double and m < 2:
                    # Light and Regular can have full-width caps but pinch
                    # where the two arcs part. Measure both legs there.
                    stem = inner[0][0] - outer[0][0]
                    assert stem >= (52, 64)[m], (name, m, stem)
                    for a, b in ((outer, inner), (reflected_outer, reflected_inner)):
                        profile = list(stroke_profile(a, b))
                        assert min(profile[:-1]) >= .86 * stem, (name, m, profile)
                        assert profile[2] >= .90 * stem, (name, m, profile)
            if key in "ㅈㅊ":
                # When a short ㅗ or ㅛ sits under the fork of an initial,
                # keep enough room for it even in the widest shapes.
                limit = .80 if initial else .875
                for a, b in ((outer, inner), (reflected_outer, reflected_inner)):
                    middle = list(stroke_profile(a, b))
                    terminal = middle.pop()
                    assert min(middle) >= limit * terminal, (name, key, m, middle, terminal)
                    if m >= 2:
                        # Compare the normal at the cut to the straight
                        # crossbar. Finals use a slightly lighter bar.
                        bar = max(boxes, key=lambda box: max(p[m][0] for p in box)
                                  - min(p[m][0] for p in box))
                        ys = [p[m][1] for p in bar]
                        ratio = terminal / (max(ys) - min(ys))
                        assert .95 <= ratio <= (1.10 if initial else 1.14), (
                            name, key, m, ratio)
            sums = []
            for left, right in ((outer, reflected_outer), (inner, reflected_inner)):
                for i, ((x, y), (u, v)) in enumerate(zip(left, right, strict=True)):
                    if not independent or i in (0, 4):
                        assert y == v, (name, key, m, y, v)
                    sums.append(x + u)
            # Integer rounding of scaled components at TTF export.
            if not independent:
                assert max(sums) - min(sums) <= 2, (name, key, m, sums)
            axes.append((min(sums) + max(sums)) / 2)  # twice the centre X
        if double:
            left, right = groups
            assert left[3][-1][0] > right[0][-1][0], name
            assert abs(left[2][-1][0] - right[1][-1][0]) <= 3, name
            shifts = []
            for a, b in zip(left, right, strict=True):
                for i, ((x, y), (u, v)) in enumerate(zip(a, b, strict=True)):
                    if not independent or i in (0, 4):
                        assert y == v, name
                    shifts.append(u - x)
            if independent:
                # Keep both stems equally heavy while their curves
                # reach the outer cuts and the shared inner join.
                widths = [pair[1][0][0] - pair[0][0][0] for pair in groups]
                assert min(widths) > 0 and abs(widths[0] - widths[1]) <= 2, (name, widths)
            else:
                assert max(shifts) - min(shifts) <= 2, (name, key, m, shifts)

        if key not in "ㅈㅉㅊㄵ":
            continue
        rects = []
        for box in boxes:
            xs, ys = zip(*(p[m] for p in box))
            rects.append((min(xs), min(ys), max(xs), max(ys)))
        rects.sort()
        if key == "ㄵ":
            rects = rects[-1:]
        if key == "ㅊ":
            axes *= 2
            tick = max(rects, key=lambda r: r[3])
            bar = max(rects, key=lambda r: r[2] - r[0])
            # Measure the exposed part only. The short upright extends
            # into the bar, and the overlap varies with the weight.
            minimum = (50, 48, 46, 50) if initial else (65, 64, 48, 40)
            assert tick[3] - bar[3] >= minimum[m], (name, m, tick, bar)
            if m >= 2:
                # The tick and lower stem form one continuous upright.
                stem = tuple(arc[0][0] for arc in groups[0][:2])
                assert (tick[0], tick[2]) == stem, (name, m, tick, stem)
        if key == "ㅉ":
            a, b = rects
            assert a[2] < b[0] and abs((a[2]-a[0]) - (b[2]-b[0])) <= 2, name
            # Preserve full-length bars even if a stem is off centre.
            for (x, y, u, top), group in zip(rects, groups, strict=True):
                assert x < group[0][0][0] < group[1][0][0] < u, (name, m)
                outer, inner, _, right = group
                assert top > inner[0][1] > outer[0][1], (name, m)
                if right[-1][0] - outer[-1][0] >= 1.44 * (y - inner[-1][1]):
                    assert outer[0][1] >= y, (name, m)
            continue
        for (x, y, u, v), centre in zip(rects, axes, strict=True):
            assert abs(x+u-centre) <= 2, (name, key, m, x, u, centre)
            if key == "ㄵ":
                assert y > groups[0][0][0][1], (name, key, m, y)
        if bar_bottom:
            bar = max(rects, key=lambda r: r[2] - r[0])
            check_junction(groups[0], bar, m, name)


def check_bend(font, cmap):
    """Compare the bend and terminal angle with 가 at each master."""
    def cuts(char):
        for path in glyph_data(font, cmap[ord(char)])[-1]:
            if all(on for on, _ in path):
                continue
            for i, (on, point) in enumerate(path):
                j = (i + 1) % len(path)
                if on and path[j][0] and not path[i-1][0] and not path[(j+1) % len(path)][0]:
                    yield [abs((x-u)/(y-v)) for (x, y), (u, v) in
                           zip(masters(point), masters(path[j][1]), strict=True)]

    def bends(char):
        paths = glyph_data(font, cmap[ord(char)])[-1]
        # Pick the widest rectangle to measure from the bottom of
        # the crossbar, excluding the vowel and the short tick in 차.
        if char in "자차":
            bar = max((path for path in paths if len(path) == 4),
                      key=lambda path: max(p[0][0] for _, p in path) - min(p[0][0] for _, p in path))
            bottom = [min(masters(p)[m][1] for _, p in bar) for m in range(4)]
        for path in paths:
            for i, (on, _) in enumerate(path):
                if not on or path[(i+1) % len(path)][0]:
                    continue
                pts = [path[(i+j) % len(path)][1] for j in range(5)]
                for m, curve in enumerate(zip(*map(masters, pts), strict=True)):
                    (x, y), a, b, c, (u, v) = curve
                    if char != "가":
                        ys = [masters(p)[m][1] for on, p in path if on]
                        top, ratio = (max(ys), .19) if char == "사" else (bottom[m], .118)
                        if min(y, v) > min(ys):  # upper corner of the cut
                            assert abs(top - max(y, v) - ratio*(top-min(ys))) <= .501, (char, m, curve)
                    # Midpoint of the middle quadratic with two implied
                    # endpoints. Normalize by the run and rise of this edge.
                    dx, dy = ((p + 6*q + r) / 8 for p, q, r in zip(a, b, c))
                    yield m, abs((dx-x)/(u-x) - (dy-y)/(v-y))

    reference = [value for _, value in bends("가")]
    slope, = cuts("가")
    assert len(reference) == 8
    for char in "사자차":
        left, right = cuts(char)
        for ref, l, r in zip(slope, left, right, strict=True):
            assert max(abs(l-ref), abs(r-ref)) <= .035, (char, l, r, ref)
        edges = list(bends(char))
        assert len(edges) == 16
        for m, bend in edges:
            # The taller 사 uses a shorter arc than the wider ㄱ.
            target = (reference[m] + reference[m+4]) / 2
            assert target - .075 <= bend <= target + .015, (char, m, bend)


def check_redraw(original, build, cp, name, expansion=None):
    branches = restyled(cp)
    assert branches, name
    assert original[0][0] == build[0][0] and original[1:3] == build[1:3], name
    bearing = expansion[2][0] if expansion else 0
    if 0xAC00 <= cp <= 0xD7A3 and jamo(cp)[0] in "ㅈㅊ":
        # A centred bar can take over the left bearing from a foot, or
        # vice versa. The X extrema of the curved feet are checked below.
        assert build[0][1] == min(p[0][0] for ring in build[-1] for _, p in ring)
        assert abs(original[0][1] - build[0][1] - bearing) <= 7, name
    else:
        assert original[0][1] - build[0][1] == bearing, name
    old = list(original[-1])
    new = []
    for path in build[-1]:
        if path in old:
            old.remove(path)
        else:
            new.append(path)
    parts = jamo(cp) if 0xAC00 <= cp <= 0xD7A3 else chr(cp)
    doubles = sum(k in "ㅆㅉ" for k in parts)
    assert len(new) == len(old) + doubles, name
    assert sum(not on for path in new for on, _ in path) == 6 * branches, name
    if expansion:
        _, widths, left = expansion
        assert all(w == 2*d for w, d in zip(widths, left, strict=True))
        moves = [left]
    else:
        moves = []
    moves.append((0, 0, 0, 0))

    def same_bar(path, ref):
        if len(path) != 4 or len(ref) != 4 or not all(on for on, _ in ref):
            return False
        # Keep both Y edges and the full width of the release crossbar.
        # The short tick of ㅊ instead matches the lower stem in Bold
        # and Heavy. Identify it in Light before it grows wider.
        xs = [p[0][0] for _, p in ref]
        tick = "ㅊ" in parts and max(xs) - min(xs) < 100
        for m in range(4):
            x, y = zip(*(masters(p)[m] for _, p in path))
            u, v = zip(*(masters(p)[m] for _, p in ref))
            if cp == ord("ㅊ") and tick and m < 2:
                # The standalone tick is closer to ㅎ in length and weight.
                lift, spread = ((6, 4), (3, 2))[m]
                v = tuple(t + lift if t == max(v) else t for t in v)
                u = tuple(s + spread if s == max(u) else s - spread for s in u)
                if sorted(x) != sorted(u):
                    return False
            if sorted(y) != sorted(v):
                return False
            if not (tick and m >= 2) and max(x)-min(x) < max(u)-min(u):
                return False
            limit = (36 if doubles else 12) + max(row[m] for row in moves)
            if max(abs(s-t) for s, t in zip(sorted(x), sorted(u))) > limit:
                return False
        return True

    def same_cut(a, b, u, v):
        # The outside X stays fixed. Average the heights of the two
        # feet, including the staggered terminals in the original ㅊ.
        if a[0][1] < b[0][1]:
            a, b, u, v = b, a, v, u
        shifts = []
        for m, ((x, y), (s, t), (ox, oy), (os, ot)) in enumerate(zip(
                masters(a), masters(b), masters(u), masters(v), strict=True)):
            if abs(t-ot) > 9 or (x-s)*(ox-os) <= 0:
                return False
            # The paired arcs turn toward the horizontal at the foot.
            # Allow optical taper in Bold and Heavy, keeping the angle
            # and the outer corner of the release cut as references.
            length = hypot(ox-os, oy-ot)
            reduction = length - hypot(x-s, y-t)
            if m < 2:
                if abs(reduction) > 2.5:
                    return False
            elif not -2 <= reduction <= length * (.07 if m == 2 else .09):
                return False
            elif not doubles and reduction < .01 * length:
                return False
            shifts.append(abs(x-ox))
        return any(all(abs(x-d) <= .501 for x, d in zip(shifts, move)) for move in moves)

    def compatible(path, ref):
        if all(on for on, _ in path):
            return same_bar(path, ref)
        size = len(path)
        terminals = set()
        for i, (on, pt) in enumerate(path):
            j = (i + 1) % size
            if on and path[j][0] and not path[i-1][0] and not path[(j+1) % size][0]:
                if not any(same_cut(pt, path[j][1], u, v)
                           for (f, u), (g, v) in zip(ref, ref[1:] + ref[:1]) if f and g):
                    return False
                terminals.update((i, j))
        if not terminals or all(on for on, _ in ref):
            return False
        for m in range(4):
            top = max(masters(pt)[m][1] for on, pt in path if on)
            old_top = max(masters(pt)[m][1] for on, pt in ref if on)
            if abs(top - old_top) > (6 if doubles else 2):
                return False
        return True

    # In the release the two inward legs of each double consonant
    # share a contour. Check the join here and the spacing of the
    # two stems independently in check_double_stems.
    inner = []
    for path in new:
        possible = [p for p in old if compatible(path, p)]
        if doubles and not possible and len(path) == 12 and any(not flag for flag, _ in path):
            inner.append(path)
            continue
        assert len(possible) == 1, (name, chr(cp), len(possible))
        old.remove(possible[0])
    assert len(inner) == 2 * doubles and len(old) == doubles, name
    assert all(len(p) >= 20 for p in old), name
    # Match the replacement pair to the old centre at each master.
    # An initial and a final ㅆ may occur together, as in 썼.
    for m in range(4):
        def extent(path):
            xs, ys = zip(*(masters(p)[m] for _, p in path))
            return max(ys), min(xs) + max(xs)

        legs = sorted(map(extent, inner))
        for i, (top, axis) in enumerate(sorted(map(extent, old))):
            (y, x), (v, u) = legs[2*i:2*i+2]
            assert y == v and abs(y-top) <= 6, name
            assert abs((x+u)/2 - axis) <= 8, name


def curve_positions(cmap, generated):
    """Component shifts relative to the release."""
    positions = {}
    with (HERE / "curve-positions.csv").open(encoding="utf-8", newline="") as file:
        rows = csv.reader(file)
        assert next(rows) == ["glyph", "component", "y300", "y400", "y700", "y900"]
        for char, role, *values in rows:
            cp = ord(char)
            name = cmap[cp]
            assert name not in generated and name not in positions, char
            lead, vowel, final = jamo(cp)
            shifts = tuple(map(int, values))
            if role == "initial":
                assert lead in "ㅅㅆㅈㅉㅊ" and vowel in "ㅗㅛㅘㅙㅚ", char
                assert all(0 <= dy <= 56 for dy in shifts), char
            elif role == "initial+stem":
                assert char == "쐤" and shifts == (25, 17, -3, -28)
            else:
                assert role == "final" and final == "ㅅ" and vowel in "ㅠㅟ", char
                assert all(-10 <= dy <= 0 for dy in shifts), char
            positions[name] = cp, role, shifts
    # The only horizontal repositioning of a release initial. Its six
    # recombinations share the same position and are checked below.
    positions[cmap[ord("쟙")]] = ord("쟙"), "initial-x", (0, 0, -7, -14)
    return positions


def boundaries(cp, count):
    _, vowel, final = jamo(cp)
    end = count - FINAL_COUNT[final]
    start = end - sum(medial_layout(vowel)) - int(vowel in "ㅗㅛㅜㅠㅡ" + COMPOUND)
    return start, end


def check_jya_spacing(font, cmap):
    """Keep the right leg of ㅈ clear of ㅑ across all 27 finals."""
    for cp in range(ord("쟈") + 1, ord("쟈") + 28):
        for weight, _, paths in outlines(font, cmap[cp]):
            start, end = boundaries(cp, len(paths))
            gap = bounds(paths[start:end])[0] - bounds(paths[:start])[2]
            assert gap >= 7 - 1e-6, (chr(cp), weight, gap)


def initial_widths(cmap, generated):
    """Width increases and left extensions for initials in release syllables."""
    widths = {}
    with (HERE / "initial-widths.csv").open(encoding="utf-8", newline="") as file:
        rows = csv.reader(file)
        assert next(rows) == ["glyph", "width300", "width400", "width700", "width900",
                              "left300", "left400", "left700", "left900"]
        for char, *values in rows:
            cp = ord(char)
            name = cmap[cp]
            assert name not in generated and name not in widths, char
            increase, left = tuple(map(int, values[:4])), tuple(map(int, values[4:]))
            assert len(increase) == len(left) == 4
            assert 0 < increase[0] <= 76 and list(increase) == sorted(increase, reverse=True)
            assert all(0 <= d <= w for d, w in zip(left, increase, strict=True))
            assert jamo(cp)[0] in "ㄱㅋㅁㅂㅃㅅㅆㅈㅉㅊㅌㅍ", char
            widths[name] = cp, increase, left
    return widths


def rounded_giyeok(original, build, name):
    # Widening a quadratic can force TrueType to store explicit integer
    # deltas in place of the reference's fractional IUP interpolation.
    from fontTools.misc.roundTools import otRound

    def initial(contours):
        curves = [p for p in contours if any(not flag for flag, _ in p)]
        return max(curves, key=lambda p: max(point[0][1] for _, point in p))

    ref = initial(original[-1])
    edited = initial(build[-1])
    for (flag, a), (new_flag, b) in zip(ref, edited, strict=True):
        assert flag == new_flag and a[0] == b[0], name
        for old, new in zip(a[1:], b[1:], strict=True):
            assert new == old or new == tuple(map(otRound, old)), name
    return (*original[:3], sorted(edited if p is ref else p for p in original[-1]))


def double_caps(paths):
    """Read the straight edges shared by each pair of legs, below any crossbar."""
    caps = []
    for path in paths[:4]:
        top = max(y for _, y in path)
        xs = [x for x, y in path if y == top]
        caps.append((min(xs), max(xs)))
    assert caps[0] == caps[1] and caps[2] == caps[3], caps
    return caps[0], caps[2]


def check_jj_stems(font, name, cp):
    # Check the exported result because horizontal scaling changes the
    # thickness of the two stems without changing the bar thickness.
    for weight, _, paths in outlines(font, name, (700, 800, 900)):
        first, second = double_caps(paths)
        left, _, right, _ = bounds(paths[:4])
        normal = {700: 95, 800: 116, 900: 136}[weight]
        minimum = normal * min(1, (right - left) / 505)
        for (x, end), crossbar in zip((first, second), paths[4:6], strict=True):
            _, y, _, top = bounds([crossbar])
            assert end - x >= max(minimum, .93 * (top - y)) - .01, (
                chr(cp), weight, end - x, top - y)
        assert second[0] - first[1] >= 32, (chr(cp), weight, first, second)


def check_ddye_widths(font, cmap):
    """Keep both ㄷ stems and all four bar lengths in step with 떼 and 떽."""
    def profile(paths):
        left = bounds(paths[:6])[0]
        # The two lower bars occur in either order depending on the donor.
        return sorted((x - left, r - left) for x, _, r, _ in
                      (bounds([p]) for p in paths[:6]))

    weights = range(300, 901, 10)
    models = {(a, w): profile(p) for a in "떼떽"
              for w, _, p in outlines(font, cmap[ord(a)], weights)}
    for final in range(28):
        cp = ord("뗴") + final
        for weight, _, paths in outlines(font, cmap[cp], weights):
            model = models["떽" if final else "떼", weight]
            for actual, expected in zip(profile(paths), model, strict=True):
                assert max(abs(a - b) for a, b in zip(actual, expected)) <= 1.01, (
                    chr(cp), weight, actual, expected)
            stem, _, upper, lower = (bounds([p]) for p in paths[6:10])
            assert abs(upper[0] - lower[0]) < .01, (chr(cp), weight)
            assert stem[0] - upper[0] >= (76 if final else 100), (chr(cp), weight)


def check_matching_initials(font, cmap):
    """Adding a second vowel arm must not move the initial in these pairs."""
    for target, reference, count, allowance in (("꼑", "껙", 4, 0), ("뗴", "떼", 6, 10)):
        for (weight, _, p), (_, _, q) in zip(
                outlines(font, cmap[ord(target)]), outlines(font, cmap[ord(reference)]),
                strict=True):
            assert p[:count] == q[:count], (target, reference, weight)
            # The first upright makes room for two arms inside ㄸ in Heavy.
            shift = bounds([p[count]])[0] - bounds([q[count]])[0]
            assert -.01 <= shift <= allowance + .01, (target, reference, weight, shift)


def check_jjye_widths(original, build, cmap):
    """Use release 쩨 and 쩽 as width references for the two forms of ㅉ + ㅖ."""
    widths = {}
    for model in "쩨쩽":
        for weight, _, paths in outlines(original, cmap[ord(model)]):
            # The release stores the three contours of ㅔ first, followed
            # by the legs (one shared contour) and two bars of ㅉ.
            left, _, right, _ = bounds(paths[3:8])
            widths[model, weight] = right - left

    for final in range(28):
        cp = ord("쪠") + final
        model = "쩽" if final else "쩨"
        for weight, _, paths in outlines(build, cmap[cp]):
            left, _, right, _ = bounds(paths[:6])
            target = widths[model, weight]
            # Match Light and Regular. Leave room in the heavier masters
            # for both left-facing arms, even over the high ㅊ and ㅎ.
            ratio = 1 if weight <= 400 else (.92 if final else .95)
            assert ratio * target - 1 <= right - left <= target + 1, (
                chr(cp), weight, right - left, target)


def check_e_ye_arms(font, cmap):
    """Check arm projection, position and contact in the exported outlines."""
    # Minimum projection outside the upright in open and closed forms.
    lengths = {"졔": (102, 84), "쩨": (87, 75), "쪠": (82, 71), "쳬": (105, 80)}
    for base, minimum in lengths.items():
        for final in range(28):
            cp = ord(base) + final
            for weight, _, paths in outlines(font, cmap[cp]):
                start, end = boundaries(cp, len(paths))
                stem, _, *arms = (bounds([p]) for p in paths[start:end])
                for x, y, right, high in arms:
                    # Check both the visible length and the connection
                    # inside the upright, especially in the open ㄴ form.
                    assert stem[0] - x >= minimum[bool(final)] and right - stem[0] >= 25, (
                        chr(cp), weight, x)
                    covered = covered_arm_fraction(paths[:start], x, y, stem[0], high)
                    limit = .05 if base == "졔" else .08
                    assert covered <= limit, (chr(cp), weight, covered)
                    if base == "쳬" and weight >= 700:
                        # Count only the part of the arm visible beside ㅊ.
                        visible = (stem[0] - x) * (1 - covered)
                        target = (102 if final else 127) - (weight - 700) * (.14 if final else .12)
                        assert visible >= target, (chr(cp), weight, visible)
                    if base in "졔쳬" and weight >= 700:
                        assert high - y >= 82 + (weight - 700) * .115, (chr(cp), weight, y, high)
                if base == "쩨":
                    continue
                upper, lower = arms
                assert abs(upper[0] - lower[0]) < .01 and upper[1] - lower[3] >= 30, (
                    chr(cp), weight, upper, lower)
                center = (upper[3] + lower[1]) / 2
                if final:
                    _, bottom, _, top = bounds(paths[:start])
                    assert abs(center - (top + bottom) / 2) <= 40, (chr(cp), weight)
                    assert abs(center - (stem[1] + stem[3]) / 2) <= 50, (chr(cp), weight)
                else:
                    # In the tall form both arms fit under the top bar.
                    bar = bounds([paths[5 if base == "쪠" else 2]])
                    assert bar[1] - upper[3] >= 6, (chr(cp), weight, bar, upper)
                if base == "졔" and final and weight >= 700:
                    assert upper[0] - bounds([paths[2]])[2] >= 8, (chr(cp), weight)
                if base == "쳬" and final:
                    # Leave at least a third of the upper arm below the
                    # cap of ㅊ, even when the two strokes touch.
                    cap = bounds([paths[2]])
                    assert cap[1] - upper[1] >= (upper[3] - upper[1]) / 3, (chr(cp), weight)


def check_double_spacing(font, name, cp):
    """The gap towards the vowel must be at least the gap inside ㅆ or ㅉ."""
    feet, uprights, _ = medial_layout(jamo(cp)[1])
    assert uprights
    near = None
    for weight, _, paths in outlines(font, name):
        start, end = boundaries(cp, len(paths))
        if near is None:
            # Some release designs (쐈, 쒜) store the bars first. Identify
            # verticals by their widths in Light, then follow the same
            # upright through Heavy. Skip the short stem of ㅗ or ㅜ.
            boxes = [bounds([p]) for p in paths[start:end]]
            order = sorted(range(len(boxes)), key=lambda i: boxes[i][2] - boxes[i][0])
            verticals = sorted(order[:feet+uprights], key=lambda i: boxes[i][0])
            near = start + verticals[feet]
        first, second = double_caps(paths)
        inside = second[0] - first[1]
        outside = min(x for x, _ in paths[near]) - second[1]
        assert inside > 0 and outside >= inside - 1e-6, (chr(cp), weight, inside, outside)


def check_double_stems(original, build, cmap, generated):
    """Use the original centres only for vowels without an upright to the right."""
    saved = {}
    with (HERE / "double-stems.csv").open(encoding="utf-8", newline="") as file:
        rows = csv.reader(file)
        assert next(rows) == ["glyphs"] + [f"{s}{w}" for w in (300, 400, 700, 900)
                                            for s in ("left", "right")]
        for chars, *values in rows:
            assert len(values) == 8
            for ch in chars:
                assert ch not in saved and cmap[ord(ch)] in generated
                assert jamo(ord(ch))[0] in "ㅆㅉ"
                saved[ch] = tuple(map(float, values))

    def centres(font, name, count):
        # The release has one shared contour for the inner legs.
        # Exclude horizontal bars and use the highest non-rectangles
        # to avoid the final, which can itself be ㅆ.
        paths = [p for p in glyph_data(font, name)[-1] if len(p) > 4]
        paths.sort(key=lambda p: max(pt[0][1] for _, pt in p), reverse=True)
        for m in range(4):
            xs = []
            for path in paths[:count]:
                cap = [masters(pt)[m] for on, pt in path if on]
                top = max(y for _, y in cap)
                xs.extend(x for x, y in cap if y == top)
            assert len(xs) == 8, name
            xs.sort()
            for j in (0, 4):
                yield (xs[j] + xs[j+3]) / 2

    beside = stacked = 0
    for cp in range(0xAC00, 0xD7A4):
        lead, vowel, _ = jamo(cp)
        if lead not in "ㅆㅉ":
            continue
        name = cmap[cp]
        if lead == "ㅉ":
            check_jj_stems(build, name, cp)
        if medial_layout(vowel)[1]:
            check_double_spacing(build, name, cp)
            beside += 1
            continue
        ref = saved[chr(cp)] if name in generated else centres(original, name, 3)
        for x, expected in zip(centres(build, name, 4), ref, strict=True):
            assert abs(x - expected) <= .501, (chr(cp), x, expected)
        stacked += 1
    assert (beside, stacked, len(saved)) == (896, 280, 222)
    print(f"Checked {beside} double initials beside vowel stems and {stacked} above vowels.")


def check_sswae(font, cmap):
    """Keep both ㅆ tops level relative to the near upright of ㅙ."""
    for cp in range(ord("쐐"), ord("쐐") + 28):
        for weight, _, paths in outlines(font, cmap[cp]):
            start, end = boundaries(cp, len(paths))
            initial = paths[:start]
            near = bounds([paths[start+1]])
            stem = bounds([paths[start]])
            cross = bounds([paths[end-1]])
            tops = [bounds(initial[:2])[3], bounds(initial[2:])[3]]
            if cp == ord("쐐"):
                assert all(25.9 <= near[3] - top <= 27.1 for top in tops)
                assert bounds(initial)[1] - stem[3] >= 28
            else:
                assert all(abs(near[3] - top - 18) < .01 for top in tops), (chr(cp), weight)
                assert bounds(initial)[1] - cross[3] >= 20, (chr(cp), weight)
                assert stem[3] - bounds(initial)[1] >= 30, (chr(cp), weight)


def spaced_stems(cp):
    lead, vowel, _ = jamo(cp)
    if lead == "ㅃ":
        return vowel not in "ㅗㅛㅜㅠㅡ"
    if lead in "ㅁㅂ":
        return vowel in "ㅐㅒㅔㅖㅙㅞ"
    return lead in "ㄱㄲㅋ" and vowel in "ㅙㅞ"


def component_shifts(path, labels, applies, cmap, generated):
    """Read the allowed movements of original outlines at the four peaks."""
    shifts = {}
    with (HERE / path).open(encoding="utf-8", newline="") as file:
        rows = csv.reader(file)
        assert next(rows) == ["glyph"] + [f"{k}{w}" for k in labels for w in (300, 400, 700, 900)]
        for char, *values in rows:
            cp = ord(char)
            name = cmap[cp]
            assert 0xAC00 <= cp <= 0xD7A3 and applies(cp), char
            assert name not in generated and name not in shifts, char
            assert len(values) == 4 * len(labels), char
            shifts[name] = list(zip(*[map(int, values[i:i+4]) for i in range(0, len(values), 4)]))
    return shifts


def upright_indices(cp, start, end):
    # The release ㅙ of 괬 stores the right stem, arm and left stem in that order.
    if chr(cp) == "괬":
        return start + 3, start + 1, [start + 2], start + 4
    _, vowel, _ = jamo(cp)
    feet, stems, arms = medial_layout(vowel)
    first = start + feet
    last = first + stems - 1
    bars = list(range(last + 1, end))
    cross = None
    if vowel in COMPOUND:
        cross = bars.pop(0 if vowel in "ㅝㅞ" else -1)
    assert len(bars) == arms
    return first, last, bars, cross


def check_stems(font, cmap):
    """Compare the open widths between consecutive parallel stems."""
    for cp in range(0xAC00, 0xD7A4):
        if not spaced_stems(cp):
            continue
        lead, vowel, _ = jamo(cp)
        # Restoring the ㅃ stems must leave room for the vowel arms.
        minimum = {"ㅒ": 37, "ㅖ": 47, "ㅙ": 37}.get(vowel, 15) if lead == "ㅃ" else 15
        for weight, _, paths in outlines(font, cmap[cp]):
            start, end = boundaries(cp, len(paths))
            first, last, _, _ = upright_indices(cp, start, end)
            boxes = [bounds([p]) for p in paths[:end]]
            gaps = [boxes[first][0] - bounds(paths[:start])[2]]
            if lead == "ㅃ":
                gaps.extend((boxes[2][0] - boxes[1][0], boxes[1][2] - boxes[2][2]))
            if first != last:
                gaps.append(boxes[last][0] - boxes[first][2])
            assert min(gaps) >= minimum and max(gaps) - min(gaps) <= 1.01, (chr(cp), weight, gaps)


def undo_stems(cp, rings, shifts):
    """Reverse just the X motion of each stem and the bar ends attached to it."""
    lead, vowel, _ = jamo(cp)
    center, edge, upright, stem, bar = shifts
    start, end = boundaries(cp, len(rings))
    first, _, arms, cross = upright_indices(cp, start, end)

    def adjust(index, left, right):
        ring = rings[index]
        xs = [x for x, _ in ring]
        middle = (min(xs) + max(xs)) / 2
        ring[:] = [(x - (left if x < middle else right), y) for x, y in ring]

    if lead == "ㅃ":
        adjust(0, 0, edge)
        adjust(1, 0, edge)
        adjust(2, center, center)
    adjust(first, upright, upright)
    if stem:
        assert vowel in "ㅘㅙㅚ"
        adjust(start, stem, stem)
    if bar:
        adjust(cross, 0, bar)
    for arm in arms:
        if vowel in "ㅓㅔㅕㅖ":
            adjust(arm, edge, upright)
        else:
            adjust(arm, upright, upright if vowel == "ㅞ" else 0)


def stacked_bars(cp):
    lead, vowel, final = jamo(cp)
    # 뢸 is the unchanged spacing reference. A descending medial or
    # a pointed final doesn't leave a fourth parallel band of white.
    return (chr(cp) != "뢸" and lead in "ㄹㅌ" and vowel in "ㅗㅛㅘㅙㅚㅡㅢ"
            and final in "ㄱㄲㄳㄷㄹㄺㄻㄼㄽㄾㄿㅀㅁㅈㅋㅌㅍ")


def three_bars(cp):
    lead, vowel, final = jamo(cp)
    return lead in "ㄹㅌ" and vowel in "ㅗㅛㅜㅠㅡ" and final != "-"


def check_bars(font, cmap):
    """Include the space above the top horizontal of the final."""
    for cp in range(0xAC00, 0xD7A4):
        fourth = stacked_bars(cp)
        if not (fourth or three_bars(cp)):
            continue
        _, vowel, final = jamo(cp)
        # Track the same left-hand bar across all weights. Measuring
        # afresh in Heavy can pick the thick caps of ㅅ or ㅂ instead.
        # Under a full-width vowel allow for the projecting ㅎ of ㅀ.
        left_bar = fourth and final in PAIRS + "ㄲ" and not (final == "ㅀ" and vowel in "ㅗㅛㅡ")
        edge = None
        for weight, _, paths in outlines(font, cmap[cp]):
            start, end = boundaries(cp, len(paths))
            initial, tail = paths[:start], paths[end:]
            cross = min((bounds([p]) for p in paths[start:end]), key=lambda b: b[0])
            if left_bar:
                if edge is None:
                    # Pick the highest long horizontal in the left half in Light.
                    center = sum(bounds(tail)[::2]) / 2
                    _, edge = max((y, (j, k)) for j, p in enumerate(tail)
                                  for k, ((x, y), (u, v)) in enumerate(zip(p, p[1:]))
                                  if y == v and abs(u - x) > 180 and (x + u) / 2 < center)
                j, k = edge
                top = tail[j][k][1]
                assert top == tail[j][k+1][1], (chr(cp), weight)
            else:
                top = bounds(tail)[3]
            _, a, b, c, d, _, bottom = sorted({y for p in initial for _, y in p}, reverse=True)
            gaps = (a - b, c - d, bottom - cross[3])
            if fourth:
                gaps += (cross[1] - top,)
            assert min(gaps) >= 15 and max(gaps) - min(gaps) <= 1.01, (chr(cp), weight, gaps)


def undo_bars(cp, rings, shifts, top=0):
    """Reverse Y translations without allowing any bar to change thickness."""
    middle, bottom, bar = shifts
    start, end = boundaries(cp, len(rings))
    edges = sorted({y for p in rings[:start] for _, y in p}, reverse=True)
    moves = dict(zip(edges, (top, top, middle, middle, bottom, bottom, bottom), strict=True))
    for ring in rings[:start]:
        ring[:] = [(x, y - moves[y]) for x, y in ring]
    cross = min(rings[start:end], key=lambda p: min(x for x, _ in p))
    cross[:] = [(x, y - bar) for x, y in cross]
    vowel = jamo(cp)[1]
    if vowel not in "ㅗㅛㅘㅙㅚ":
        return
    stems, _, _ = medial_layout(vowel)
    for ring in rings[start:start+stems]:
        tip = max(y for _, y in ring)
        ring[:] = [(x, y - (bottom if y == tip else bar)) for x, y in ring]


def check_initial_tops(font, cmap):
    """Compare the flat and upright tops above each horizontal vowel."""
    lines = {}
    for cp in range(0xAC00, 0xD7A4):
        lead, vowel, final = jamo(cp)
        if vowel not in "ㅗㅛㅜㅠㅡ" or lead not in "ㄱㄲㄴㄷㄸㄹㅁㅂㅃㅋㅌㅍ":
            continue
        for weight, _, paths in outlines(font, cmap[cp]):
            start, _ = boundaries(cp, len(paths))
            group = lines.setdefault((vowel, final, weight), {})
            group[lead] = bounds(paths[:start])[3]
    for (vowel, final, weight), group in lines.items():
        assert len(group) == 12
        assert max(group.values()) - min(group.values()) <= 32, (vowel, final, weight, group)
        if vowel == "ㅗ" and final == "ㄴ":
            assert abs(group["ㄷ"] - group["ㄹ"]) <= 3.01, (weight, group)


def check_medial_arms(cp, weight, paths, start, uprights, arms):
    """Test the joint at the upright separately from the portion visible beside the initial."""
    lead, vowel, _ = jamo(cp)
    stems = [bounds([paths[i]]) for i in uprights]
    bars = [bounds([paths[i]]) for i in arms]
    left = vowel in "ㅓㅔㅕㅖㅝㅞ"
    for x, y, right, top in bars:
        # Only the front upright is joined in ㅔ, ㅖ and ㅞ. The two
        # horizontal strokes in ㅒ must each meet both uprights.
        for a, b, r, t in stems[:1] if left else stems:
            assert min(right, r) - max(x, a) >= 2 and min(top, t) > max(y, b), (
                chr(cp), weight, x, right, a, r)
        if vowel in "ㅓㅔㅕㅖ":
            edge = stems[0][0]
            hidden = covered_arm_fraction(paths[:start], x, y, edge, top)
            exposed = (edge - x) * (1 - hidden)
            # Preserve the short bridges between the evenly spaced
            # uprights of ㅃ. A curved initial leaves more space.
            minimum = {"ㅓ": 68, "ㅕ": 68, "ㅔ": 38, "ㅖ": 46}[vowel]
            if vowel == "ㅔ" and lead in "ㅇㄲ":
                minimum = 50
            if weight >= 700 and vowel in "ㅔㅖ" and lead in "ㄸㄹㅌㅍㅈㅊ":
                # The projection shortens as the upright thickens. Both
                # tips of ㅖ can graze the long flat bars of ㅍ.
                minimum = 72 + (900 - weight) * .09
                if vowel == "ㅖ" and lead == "ㅍ":
                    assert hidden <= .16, (chr(cp), weight, hidden)
                    minimum -= 10
            assert exposed >= minimum, (chr(cp), weight, exposed)
    if len(bars) == 2:
        lower, upper = sorted(bars, key=lambda box: box[1])
        assert upper[1] - lower[3] >= 18, (chr(cp), weight, lower, upper)


def final_sios_widths(paths):
    """Measure each upright once, even where the two legs share a cap."""
    caps = set()
    for path in paths:
        # The ㄱ, ㄹ and ㅂ in these clusters have only axis-aligned edges.
        if not any(x != u and y != v for (x, y), (u, v) in zip(path, path[1:])):
            continue
        top = max(y for x, y in path)
        xs = [x for x, y in path if y == top]
        caps.add((min(xs), max(xs)))
    return [right - left for left, right in sorted(caps)]


def check_light_hieuh(char, vowel, weight, paths):
    """Check the bar and both walls of ㅎ independently in closed 훠 and 훼."""
    inner, outer, bar, _ = (bounds([p]) for p in paths)
    length = bar[2] - bar[0]
    sides = inner[0] - outer[0], outer[2] - inner[2]
    bottom = inner[1] - outer[1]
    # Scaling the whole component to match 휄 also thickened the ring in
    # 훽 and 휀. The release uses different Light strokes in 훠 and 훼.
    lo, hi = (58, 59) if vowel == "ㅞ" else (56, 57)
    if weight == 400:
        lo = hi = 70
    assert all(lo - .01 <= x <= hi + .01 for x in sides), (char, weight, sides)
    if char in "훽훾휀":
        light, regular = (403 if char == "휀" else 402), 408
        assert abs(bottom - (52 if weight == 300 else 60)) < .01, (char, weight, bottom)
    elif char in "훳훴훵":
        light, regular = 439, 452
    elif char in "휏휐휑":
        light, regular = 424, 428
    elif vowel == "ㅞ":
        light, regular = 435, 438
    else:
        light, regular = 475, 482
    assert abs(length - (light if weight == 300 else regular)) < .01, (char, weight, length)


def check_release_finals(original, build, cmap, generated):
    """Compare each original final with its own proportions and clearances."""
    checked = 0
    for cp in range(0xAC00, 0xD7A4):
        _, vowel, final = jamo(cp)
        name = cmap[cp]
        if name in generated or final not in "ㄱㄲㅅㅆㄶㅎ":
            continue
        weights = range(300, 901, 100)
        for (weight, _, src), (_, _, dst) in zip(outlines(original, name, weights),
                                                  outlines(build, name, weights), strict=True):
            if weight == 300:
                # In 2.040 contours are interleaved. Identify the low legs
                # in Light, including the cap of ㅎ which sits above its ring.
                boxes = [bounds([p]) for p in src]
                if final in "ㄶㅎ":
                    ids = [i for i, (_, y, _, top) in enumerate(boxes) if y + top < 640]
                else:
                    ids = [i for i, p in enumerate(src) if len(p) > 5 and boxes[i][1] < 40]
                if vowel in "ㅗㅛㅡ":
                    bar = max(range(len(src)), key=lambda i: boxes[i][2] - boxes[i][0])
            start, end = boundaries(cp, len(dst))
            low, top = bounds([src[i] for i in ids])[1::2]
            bottom, high = bounds(dst[end:])[1::2]
            # Allow optical overhang of the redrawn arc tips.
            tolerance = 5 if final in "ㅅㅆ" else 1
            assert abs((top - low) - (high - bottom)) <= tolerance + .01, (chr(cp), weight)
            if final in "ㄶㅎ" and vowel in "ㅗㅛㅡ":
                gap = bounds(dst[start:end])[1] - high
                expected = bounds([src[bar]])[1] - top
                assert abs(gap - expected) <= 3.01, (chr(cp), weight, gap, expected)
        checked += 1
    print(f"Compared {checked} final proportions with the release at seven weights.")


def check_giyeok_cuts(char, weight, initial):
    """Compare the full oblique cut of each curved ㄱ to its own top bar."""
    bars = [bounds([p]) for p in initial if len(p) == 5]
    legs = [p for p in initial if len(p) > 5]
    assert len(legs) == (2 if jamo(ord(char))[0] == "ㄲ" else 1), char
    for leg in legs:
        # In 깖 and 껏 the inner arc ends with a short straight extension.
        # Use its leftmost corner to include the extension.
        x, y = min(leg)
        u, v = min(leg, key=lambda p: p[1])
        right = bounds([leg])[2]
        bar = min(bars, key=lambda r: (abs(r[2] - right), -r[3]))
        ratio = hypot(u - x, v - y) / (bar[3] - bar[1])
        assert 1.00 <= ratio <= 1.12, (char, weight, ratio)


def check_final_axes(families):
    """Compare each final with the other 26 under the same initial and vowel."""
    for (lead, vowel, weight), group in families.items():
        assert group.keys() == set(FINAL[1:]), (lead, vowel, weight)
        for final, (char, axis, rel, margin) in group.items():
            # Compare both the printed position and the distance from the
            # vowel. Ignore a displacement caused only by moving the upper.
            peers = [row for t, row in group.items() if t != final]
            dx = axis - median(row[1] for row in peers)
            relative = rel - median(row[2] for row in peers)
            if dx * relative <= 0:
                continue
            drift = min(dx, relative, key=abs)
            # Wide, square-ended clusters share the vowel's right edge.
            # A narrow ring sits further right. Keep their optical offsets.
            limit = 60 if final in "ㄺㄻㄼㄾㄿ" else 50 if final in "ㅆㅇ" else 40
            if (final in "ㅈㅊ" and vowel in "ㅝㅞㅟㅙ"
                    or final == "ㅆ" and vowel in "ㅏㅑㅘ"
                    or final == "ㄵ" and vowel == "ㅏ"):
                limit = 25
            elif final == "ㅆ" and margin >= 16 and vowel not in COMPOUND:
                # A full-width ㅆ with almost no right bearing cannot move
                # as far as the one in 쨌 without crowding the next glyph.
                limit = 38
            assert abs(drift) <= limit + .01, (char, weight, dx, relative, limit)


def check_upper_families(font, cmap):
    """Compare each onset/vowel combination across all 27 finals."""
    tops, family_tops, widths, bars, gaps = {}, {}, {}, {}, {}
    syllable_tops, flat_tops, near_tops = {}, {}, {}
    related_widths = {}
    mwe, yo = {}, {}
    # Shared ㅁ width and height, ㅜ width and gap for 뭬 with a final.
    # Light through Bold use the midpoint of the gaps in the release
    # 뭘 and 뮐. Heavy uses the clearance of 뭡.
    mwe_model = {300: (339, 273, 451, 56), 400: (344, 278, 451, 51),
                 700: (358, 285, 450, 38), 900: (377, 284, 442, 23)}
    # Common ㅟ height and exposed ㅛ lengths. The latter are based
    # on the six release designs for 교 with a final.
    wi_model = {300: 803, 400: 807, 700: 815, 900: 826}
    gyos_model = {300: 184, 400: 181, 700: 173, 900: 161}
    wi, mwe_tops, kku, wi_hieuh = {}, {}, {}, {}
    chwae_tops = {}
    open_caps = {}
    ttwe_gaps = {}
    bui = {}
    final_edges, upper_pairs, forms, circles = {}, {}, {}, {}
    sios_widths, ieung_positions, final_positions = {}, {}, {}
    light_axes = {}
    family_axes = {}
    # The right edge of a cluster sets the position of the whole upper
    # assembly. Compare the contours relative to its origin, including
    # the inner counter, rather than checking just the outer box.
    models = {ch: pair[0] for pair in ("웰웱", "꿸꿹꿿", "쉘쉟", "퉥퉦") for ch in pair}
    weights = range(300, 901, 100)
    for cp in range(0xAC00, 0xD7A4):
        lead, vowel, final = jamo(cp)
        feet, sides, arm_count = medial_layout(vowel)
        master_widths = []
        for weight, advance, paths in outlines(font, cmap[cp], weights):
            medial_start, end = boundaries(cp, len(paths))
            # Skip the duplicate upright between the initial and medial
            # in 껴 when measuring both the initial and the vowel.
            start = medial_start - int(chr(cp) == "껴")
            left, bottom, right, top = bounds(paths[:start])
            if weight >= 700 and lead in "ㄱㄲㅋ" and vowel in "ㅏㅐㅑㅒㅓㅔㅕㅖㅣ":
                check_giyeok_cuts(chr(cp), weight, paths[:start])
            if weight in (300, 400, 700, 900):
                master_widths.append(right - left)
            if weight >= 700 and vowel in "ㅏㅑㅓㅕㅐㅒㅔㅖ":
                related_widths[lead, vowel, final, weight] = right - left
            if sides:
                # The contour order varies in the release. Identify the
                # verticals in Light and skip the short stem of ㅗ or ㅜ.
                if weight == 300:
                    boxes = {i: bounds([paths[i]]) for i in range(medial_start, end)}
                    thin = sorted(boxes, key=lambda i: boxes[i][2] - boxes[i][0])
                    verticals = sorted(thin[:feet+sides], key=lambda i: boxes[i][0])
                    uprights = verticals[feet:]
                    arm_indices = thin[feet+sides:]
                    if vowel in COMPOUND:
                        arm_indices.remove(min(arm_indices, key=lambda i: boxes[i][0]))
                    assert len(arm_indices) == arm_count, chr(cp)
                if arm_count:
                    check_medial_arms(cp, weight, paths, start, uprights, arm_indices)
                heights = tuple(bounds([paths[i]])[3] for i in uprights)
                # Read the long uprights from the inside out. In ㅙ and ㅞ
                # this skips the short stroke attached to the horizontal bar.
                assert len(heights) == sides and top <= heights[0] + .01, (
                    chr(cp), weight, top, heights)
                assert heights[0] <= heights[-1] + .01, (chr(cp), weight, heights)
                if weight >= 700 and lead in "ㄱㄲㄴㄷㄸㄹㅁㅂㅃㅈㅉㅋㅌㅍ":
                    # A near tie can make a heavy flat top look higher (붠).
                    assert heights[0] >= top + 10 - .01, (
                        chr(cp), weight, top, heights)
                if chr(cp) in "뀧륗":
                    assert abs(wi.setdefault(weight, heights[0]) - heights[0]) < .01
                    if weight in wi_model:
                        assert abs(heights[0] - wi_model[weight]) < .01
                if lead + vowel == "ㅁㅞ" and final != "-":
                    model = mwe_tops.setdefault(weight, heights)
                    assert all(abs(x-y) < .01 for x, y in zip(heights, model, strict=True))
            # A level initial alone can hide a short ㅣ, as in 뀖 beside 뀧.
            # Include the outer stroke in the silhouette, keeping the
            # independent check against the inner stroke above.
            ink_top = max(top, heights[-1]) if sides else top
            if lead in "ㅊㅎ":
                # Only the part of the upright above the bar is visible.
                bar, tick = (bounds([path]) for path in paths[start-2:start])
                exposed = tick[3] - bar[3]
                assert tick[1] <= bar[3] and exposed >= (53 if lead == "ㅊ" else 43), (
                    chr(cp), weight, bar, tick)
                if final == "-" and vowel in "ㅏㅐㅑㅒㅓㅔㅕㅖㅣ":
                    # 차·하 and their peers share a cap length. Bold and
                    # Heavy also share the same top line.
                    length, tip = open_caps.setdefault(weight, (exposed, tick[3]))
                    assert abs(exposed - length) < .01, (chr(cp), weight, exposed, length)
                    if weight >= 700:
                        assert abs(tick[3] - tip) < .01, (chr(cp), weight, tick, tip)
                    if chr(cp) == "하":
                        assert abs(tick[3] - heights[0]) < .01, (weight, tick, heights)
                        if weight == 900:
                            assert abs(exposed - 111) < .01, exposed
                if lead == "ㅎ" and weight == 900:
                    minimum = {"훨": 47, "휄": 48}.get(chr(cp), 40)
                    assert exposed >= minimum, (chr(cp), bar, tick)
                if lead == "ㅊ" and final == "-" and weight <= 400:
                    # With no final, there is room for a cap as long as in 휘.
                    assert exposed >= (113 if weight == 300 else 110), (chr(cp), weight, bar, tick)
            if lead + vowel == "ㅊㅙ":
                # Include open 쵀. The crossbar can move to accommodate a
                # taller final, but the two uprights should not rise with it.
                model = chwae_tops.setdefault(weight, ink_top)
                assert abs(ink_top - model) < .01, (chr(cp), weight, ink_top, model)
            if lead in "ㄱㄲㄴㄷㄸㄹㅁㅂㅃㅋㅌㅍ":
                tops.setdefault((vowel, final, weight), []).append(top)
                flat_tops.setdefault((vowel, final, weight), []).append(ink_top)
            if lead == "ㄸ" and (vowel == "ㅞ" or chr(cp) in "뛰뜀"):
                # Use the space below both ㄷ strokes in 뜀 for all 27
                # finals of 뛔. The open pair 뛔 and 뛰 has more room.
                cross = min((bounds([path]) for path in paths[start:end]),
                            key=lambda box: box[0])
                gap = bottom - cross[3]
                ttwe_gaps.setdefault((weight, final == "-"), {})[chr(cp)] = gap
            if lead in "ㅂㅃ" and vowel == "ㅢ":
                # Compare 쁴 with 븨, reserving space for the same final.
                _, base, _, bar_top = bounds([paths[end - 1]])
                gap = bottom - bar_top
                if lead == "ㅂ":
                    bui[final, weight] = gap, base
                else:
                    model, baseline = bui[final, weight]
                    tolerance = 0 if final == "-" else 9
                    assert abs(gap - model) <= tolerance + .01, (chr(cp), weight, gap, model)
                    if final == "-":
                        assert abs(base - baseline) < .01, (chr(cp), weight, base, baseline)
            if final == "-":
                continue
            if final in FINAL_TICK:
                bar = bounds([paths[end + 2]])
                tick = bounds([paths[end + FINAL_TICK[final]]])
                assert tick[1] <= bar[3] and tick[3] - bar[3] >= 44, (
                    chr(cp), weight, bar, tick)
            if lead == "ㅎ" and vowel in "ㅝㅞ" and weight in (300, 400):
                check_light_hieuh(chr(cp), vowel, weight, paths[:start])
            x0, _, x1, _ = bounds(paths[end:])
            center = (x0 + x1) / 2
            if sides:
                # Ignore rightward vowel arms and measure the designed
                # alignment edge (e.g. the bar of ㅊ, not its curved tip).
                outer = bounds([paths[uprights[-1]]])[2]
                inset = outer - final_edge(paths[end:], final)
                middle = (bounds(paths[:end])[0] + outer) / 2
                if weight <= 400 and vowel in "ㅓㅕㅣㅚㅝㅟㅢ" and final in "ㅁㅂㅅㅈㅊ":
                    axes = light_axes.setdefault((lead, vowel, weight), {})
                    axes[final] = outer - center
                if final in ALIGNED:
                    assert abs(inset) <= 5.01, (chr(cp), weight, inset)
            else:
                x, _, u, _ = bounds(paths[start:end])
                middle = (x + u) / 2
                inset = advance / 2 - center
            positions = final_positions.setdefault((vowel, final, weight), {})
            positions[chr(cp)] = inset, middle - center
            family = family_axes.setdefault((lead, vowel, weight), {})
            relative = center - (outer if sides else middle)
            family[final] = chr(cp), center - advance / 2, relative, advance - x1
            syllable_tops.setdefault((lead, vowel, weight), []).append(ink_top)
            if sides:
                near_tops.setdefault((lead, vowel, weight), []).append(heights[0])
            if final in "ㄳㄽㅄㅆ":
                stems = final_sios_widths(paths[end:])
                assert len(stems) == (2 if final == "ㅆ" else 1), (chr(cp), weight, stems)
                sios_widths.setdefault((lead, vowel, weight), {})[final] = stems
            if lead in "ㄲㅋ" and vowel == "ㅖ":
                # The curved leg retreats to the left at the lower arm.
                # Both arms must reach it, as they do in 꼐 and 켸.
                arms = [bounds([paths[i]]) for i in range(start, end) if i not in uprights]
                lower, upper = sorted(arms, key=lambda box: box[1])
                assert lower[0] <= upper[0], (chr(cp), weight, lower, upper)
                for x, y, _, high in arms:
                    reach = extreme(paths[:start], y, high, 1, -1)
                    assert x <= reach, (chr(cp), weight, x, reach)
                if lead == "ㅋ":
                    # As in 켠 and 켤, the gap between the two arms sits
                    # just below the middle bar of ㅋ. A final ㄴ leaves
                    # more space for the pair to descend.
                    middle_bar = bounds([paths[start - 1]])
                    offset = (middle_bar[1] + middle_bar[3] - lower[3] - upper[1]) / 2
                    assert 9 <= offset <= 42, (chr(cp), weight, offset)
                    if final in "ㄱㄴ":
                        stem = bounds([paths[uprights[0]]])
                        above, below = stem[3] - upper[3], lower[1] - stem[1]
                        assert abs(above - below) <= 12, (chr(cp), weight, above, below)
            # Check both lower edges. The space left by the upper
            # components determines each final's height independently.
            if final in "ㄱㄲㅅㅆ":
                single = "ㄱ" if final in "ㄱㄲ" else "ㅅ"
                pair = lead, vowel, single, weight
                if final == single:
                    final_edges[pair] = bounds(paths[end:])[1]
                else:
                    model = final_edges.pop(pair)
                    half, extra = divmod(len(paths) - end, 2)
                    assert half and not extra, (chr(cp), weight)
                    for offset in (end, end + half):
                        low = bounds(paths[offset:offset + half])[1]
                        assert abs(low - model) < .01, (chr(cp), weight, low, model)
            if final in "ㅇㅎ":
                # Compare the actual round contours. The horizontal of
                # ㅎ extends past the circle, especially in Light.
                rings = [bounds([p]) for p in paths[end:] if len(p) > 5]
                x0, _, x1, _ = max(rings, key=lambda box: box[2] - box[0])
                center = (x0 + x1) / 2
                if final == "ㅎ":
                    # The bar and cap must stay on the same axis as the ring.
                    bars_and_cap = [bounds([p]) for p in paths[end:] if len(p) == 5]
                    assert len(bars_and_cap) == 2, (chr(cp), weight)
                    for x, _, u, _ in bars_and_cap:
                        assert abs((x + u) / 2 - center) <= 3.01, (chr(cp), weight)
                if sides:
                    circles.setdefault((vowel, weight, final), {})[chr(cp)] = outer - center
                    if final == "ㅎ":
                        assert bounds(paths[end:])[2] <= outer + .01, (chr(cp), weight)
                    else:
                        group = ieung_positions.setdefault((vowel, weight), {})
                        group[chr(cp)] = outer - x1, middle - center
                else:
                    # Some horizontal vowels (꾷, 뫃) extend farther left
                    # while the round final stays centered on the advance.
                    assert abs(center - middle) <= 10, (chr(cp), weight)
            if chr(cp) in "굣굤곡곢":
                model = upper_pairs.setdefault((vowel, weight), paths[:end])
                assert model == paths[:end], (chr(cp), weight)
            if chr(cp) in models:
                key = models[chr(cp)], weight
                shape = tuple(tuple((x - left, y - top) for x, y in path) for path in paths[:end])
                expected = forms.setdefault(key, shape)
                for actual, model in zip(shape, expected, strict=True):
                    for (x, y), (u, w) in zip(actual, model, strict=True):
                        assert max(abs(x-u), abs(y-w)) < .01, (chr(cp), weight)
            if vowel in "ㅝㅞ" and final in "ㄱㄲ":
                # Lowering a final also opens the area under the ㅜ and
                # the neighboring upright(s). Check excess space too.
                tail = bounds(paths[end:])[3]
                for i in verticals:
                    space = bounds([paths[i]])[1] - tail
                    assert 15 <= space <= 60, (chr(cp), weight, i, space)
            key = lead, vowel, weight
            family_tops.setdefault(key, []).append(top)
            widths.setdefault(key, []).append(right - left)
            if vowel in "ㅗㅛㅜㅠㅡ" + COMPOUND:
                medial = [bounds([p]) for p in paths[start:end]]
                bar = min(medial, key=lambda b: b[0])
                gaps.setdefault(key, []).append(bottom - bar[3])
                bars.setdefault(key, []).append(bar[2] - bar[0])
                if lead == "ㅆ" and vowel == "ㅛ" and weight <= 400:
                    # Measure at the two tips of ㅛ, under the curved branches.
                    clearance = min(extreme(paths[:start], box[0], box[2]) - box[3]
                                    for box in medial if box != bar)
                    assert clearance <= 75, (chr(cp), weight, clearance)
                if vowel == "ㅟ" and final == "ㅎ":
                    foot = bounds([paths[verticals[0]]])[1]
                    assert abs(foot - wi_hieuh.setdefault(weight, foot)) < .01, (chr(cp), weight)
                if chr(cp) in "뀡뀧":
                    # Compare ㄲ through the underside of ㅜ. The short
                    # stem below the bar ends differently above ㅇ and ㅎ.
                    depth = top - bar[1]
                    assert abs(kku.setdefault(weight, depth) - depth) <= 5, (chr(cp), weight)
                if lead + vowel in ("ㅃㅙ", "ㄹㅙ"):
                    stem = bounds([paths[start]])
                    assert abs(stem[0] + stem[2] - bar[0] - bar[2]) <= 1.01, (chr(cp), weight)
                if lead + vowel == "ㄱㅛ":
                    lengths = [stem[3] - bar[3] for stem in medial if stem != bar]
                    assert len(lengths) == 2 and abs(lengths[0] - lengths[1]) < .01
                    yo.setdefault(weight, {})[chr(cp)] = lengths[0]
            if lead + vowel == "ㅁㅞ":
                if weight in mwe_model:
                    sizes = right - left, top - bottom, bar[2] - bar[0], bottom - bar[3]
                    for size, expected in zip(sizes, mwe_model[weight], strict=True):
                        assert abs(size - expected) < .01, (chr(cp), weight, sizes)
                # Include the counter, not just the initial's bounding box.
                shape = tuple((x - left, y - bottom) for path in paths[:start] for x, y in path)
                model = mwe.setdefault(weight, shape)
                for actual, expected in zip(shape, model, strict=True):
                    assert all(abs(a-b) < .01 for a, b in zip(actual, expected)), (chr(cp), weight)
        # Width may change gradually in either direction across masters.
        for a, b, c in zip(master_widths, master_widths[1:], master_widths[2:]):
            assert b >= .95 * min(a, c) - 1, (chr(cp), master_widths)
    for weight in weights:
        for ref, count in (("뜀", 27), ("뛰", 1)):
            group = ttwe_gaps[weight, ref == "뛰"]
            assert len(group) == count + 1
            for char, gap in group.items():
                assert abs(gap - group[ref]) < .01, (char, weight, gap, group[ref])
    # A whole family can be narrow even if all 27 finals agree. Compare
    # the same initial and final beside vowels with as many uprights.
    for (lead, vowel, final, weight), width in related_widths.items():
        if vowel not in "ㅑㅒㅕㅖ":
            continue
        # The extra upright in ㅒ and ㅖ leaves less room for the initial.
        peers, ratio = ("ㅐㅔ", .92) if vowel in "ㅒㅖ" else ("ㅏㅓ", .94)
        ref = min(related_widths[lead, v, final, weight] for v in peers)
        assert width >= ref * ratio - 1, (lead, vowel, final, weight, width, ref)
    assert len(circles) == 16 * len(weights) * 2
    for (vowel, weight, final), insets in circles.items():
        assert len(insets) == 19
        if final == "ㅎ":
            target = median(circles[vowel, weight, "ㅇ"].values())
            group_center = median(insets.values())
            # Allow for the wider bar, but catch both individual outliers
            # (앻) and a whole group drifting left together (ㅟ).
            limit = 10 if vowel in "ㅏㅑ" else 8 if vowel in "ㅓㅕㅣㅘ" else 4
            if weight > 400:
                limit = 12 if vowel == "ㅟ" else 20
            for char, inset in insets.items():
                assert abs(inset - target) <= limit + .01, (char, weight, inset, target)
                assert inset - group_center <= 10.01, (char, weight, inset, group_center)
    assert len(ieung_positions) == 16 * len(weights)
    for (vowel, weight), group in ieung_positions.items():
        assert len(group) == 19
        edge, axis = map(median, zip(*group.values()))
        for char, (inset, offset) in group.items():
            # Flag a left shift only when the ring falls behind its
            # peers at both the right edge and the center of the upper.
            assert min(inset - edge, offset - axis) <= 8.01, (
                char, weight, inset - edge, offset - axis)
    # In 것 the tip of ㅅ can reach the upright while its apex still
    # sits left of the other finals under 거. Compare their axes relative
    # to the same upright. Under ㅜ the wider ㅈ and ㅊ span both sides
    # of the descending stroke, so only the rectangular forms are peers.
    assert len(light_axes) == 19 * 7 * 2
    for (lead, vowel, weight), axes in light_axes.items():
        peers = "ㅁㅂ" if vowel in "ㅝㅟ" else "ㅁㅂㅈㅊ"
        drift = axes["ㅅ"] - median(axes[t] for t in peers)
        assert drift <= (7 if weight == 300 else 9) + .01, (lead, vowel, weight, drift)
    assert len(family_axes) == 399 * len(weights)
    check_final_axes(family_axes)
    assert len(final_positions) == 21 * 27 * len(weights)
    for (vowel, final, weight), group in final_positions.items():
        assert len(group) == 19
        edge, axis = map(median, zip(*group.values()))
        for char, (inset, offset) in group.items():
            # Wider finals can keep one edge fixed while the center moves.
            # Flag drift only if both measures put it on the same side.
            edge_dx, center_dx = inset - edge, offset - axis
            if edge_dx * center_dx > 0:
                assert min(abs(edge_dx), abs(center_dx)) <= 10.01, (
                    char, weight, edge_dx, center_dx)
    assert not final_edges
    # Both halves of ㅆ should carry the weight of ㅅ in ㄳ, ㄽ and ㅄ.
    assert len(sios_widths) == 399 * len(weights)
    for key, group in sios_widths.items():
        left, right = group["ㅆ"]
        assert abs(left - right) < .01, (key, left, right)
        peers = [group[final][0] for final in "ㄳㄽㅄ"]
        assert all(abs(left - w) <= 2.01 for w in peers), (key, group)
        # In Light, ㄳ and ㅄ themselves can differ by three units.
        if key[2] >= 400:
            assert max(peers) - min(peers) <= 2.01, (key, peers)
    assert len(tops) == 588 * len(weights) and len(widths) == 399 * len(weights)
    assert len(flat_tops) == len(tops) and len(syllable_tops) == len(family_tops)
    assert len(near_tops) == 19 * 16 * len(weights)
    for groups, count, limit in ((tops, 12, 34), (family_tops, 27, 32),
                                 (flat_tops, 12, 18), (syllable_tops, 27, 16),
                                 (near_tops, 27, 18), (widths, 27, 36),
                                 (bars, 27, 36), (gaps, 27, 40)):
        for key, values in groups.items():
            assert len(values) == count
            assert max(values) - min(values) <= limit + .01, (key, min(values), max(values))
    for (lead, vowel, weight), values in family_tops.items():
        if lead + vowel in ("ㅎㅟ", "ㄹㅠ"):
            # 휫/휬 and 륫/륬 have the same upper design. Check both
            # the initial and the silhouette across the weight axis.
            for row in (values, syllable_tops[lead, vowel, weight]):
                single, double = (row[FINAL.index(t)-1] for t in "ㅅㅆ")
                assert abs(single - double) <= .01, (lead, vowel, weight, single, double)
        if lead + vowel == "ㅉㅕ":
            # The release 쪘 also supplies the curved branches in 쪓.
            first, second = (values[FINAL.index(t)-1] for t in ("ㅆ", "ㅀ"))
            assert abs(first - second) <= 14.01, (weight, first, second)
        if vowel not in "ㅗㅛㅜㅠㅡ":
            continue
        # Taller clusters lift the medial. Compress the initial from
        # below to compensate, keeping the tops of 쬲 and 쬻 aligned.
        spread = max(values) - min(values)
        limit = 1 if lead + vowel in ("ㅉㅛ", "ㅆㅛ") else 24
        assert spread <= limit + .01, (lead, vowel, weight, spread)
    for weight in weights:
        lengths = yo[weight]
        reference = [lengths[ch] for ch in "굔굘굠굡굣굥"]
        assert len(lengths) == 27 and abs(lengths["굤"] - lengths["굣"]) < .01
        if weight in gyos_model:
            assert abs(lengths["굤"] - gyos_model[weight]) < .01
        for ch, length in lengths.items():
            assert min(reference) - .01 <= length <= max(reference) + .01, (ch, weight)
        for group in (gaps, bars):
            values = group["ㅁ", "ㅞ", weight]
            assert max(values) - min(values) < .01, (weight, values)
        dde = family_tops["ㄸ", "ㅔ", weight]
        assert abs(dde[FINAL.index("ㄴ")-1] - dde[FINAL.index("ㄹ")-1]) < .01
    print("Checked both halves of 798 paired finals at seven weights.")
    print("Checked 399 ieung and 399 hieuh finals against their vowel groups at seven weights.")
    print("Checked 588 vowel/final groups and 399 initial/vowel families at seven weights.")


def initial_tops(cmap, generated):
    """Permitted vertical changes of release initials at the four peaks."""
    edits = {}
    with (HERE / "initial-tops.csv").open(encoding="utf-8", newline="") as file:
        rows = csv.reader(file)
        assert next(rows) == ["glyph", "mode", "top300", "top400", "top700", "top900"]
        for char, mode, *values in rows:
            name = cmap[ord(char)]
            assert name not in generated and name not in edits, char
            assert len(values) == 4 and 0 < max(abs(int(d)) for d in values) <= 30, char
            edits[name] = [(mode, int(d)) for d in values]
    return edits


def undo_tops(cp, rings, motion):
    """Undo the top adjustment while checking thicknesses and interior spacing."""
    mode, dy = motion
    if not dy:
        return
    lead, vowel, _ = jamo(cp)
    start, end = boundaries(cp, len(rings))
    initial = rings[:start]

    def shift(ring, amount, tip=False):
        top = max(y for _, y in ring)
        ring[:] = [(x, y - amount if not tip or y == top else y) for x, y in ring]

    if mode == "stack":
        assert lead in "ㄹㅌ"
        count = 4 if stacked_bars(cp) else 3
        assert dy % count == 0
        step = dy // count
        undo_bars(cp, rings, (dy-step, dy-2*step, dy-3*step), top=dy)
    elif mode == "door":
        assert lead in "ㄷㄸ"
        for ring in initial[:len(initial)//2]:
            bottom = min(y for _, y in ring)
            ring[:] = [(x, y - dy if y > bottom else y) for x, y in ring]
    elif mode == "box":
        assert lead == "ㅁ"
        for ring in initial:
            shift(ring, dy, tip=True)
    elif mode == "up":
        assert lead in "ㄴㅂㅃ"
        shift(initial[0], dy, tip=True)
        if lead == "ㅃ":
            shift(initial[2], dy, tip=True)
    elif mode == "bar":
        assert lead in "ㄱㄲㅋㅍ"
        stems = 2 if lead in "ㄲㅍ" else 1
        for ring in initial[:stems]:
            shift(ring, dy, tip=True)
        for ring in initial[stems:stems+(2 if lead == "ㄲ" else 1)]:
            shift(ring, dy)
        if lead == "ㅋ":
            shift(initial[-1], round(dy/2))
    else:
        assert mode == "move"
        for ring in initial:
            shift(ring, dy)
        if vowel in "ㅗㅛㅘㅙㅚ":
            for ring in rings[start:start+medial_layout(vowel)[0]]:
                shift(ring, dy, tip=True)


def undo_spacing(points, controls, cp, shifts, reverse):
    # Work on peak coordinates so IUP and gvar's Light-relative deltas
    # do not change the meaning of an edge adjustment.
    ends = controls.endPts
    stop = ends[boundaries(cp, len(ends))[1] - 1] + 1
    peaks = []
    for peak, motion in zip(zip(*map(masters, points[:stop])), shifts, strict=True):
        rings = [list(peak[a+1:b+1]) for a, b in zip([-1] + list(ends), ends)]
        reverse(cp, rings, motion)
        peaks.append([p for ring in rings for p in ring])
    for i, ((x, y), *rest) in enumerate(zip(*peaks)):
        points[i] = ((x, y), *((round(u-x, 9), round(v-y, 9)) for u, v in rest))


def undo_initial(points, controls, expansion):
    """Reverse the widening of straight strokes and the two giyeok outlines."""
    cp, widths, left = expansion
    lead = jamo(cp)[0]
    count, _ = boundaries(cp, len(controls.endPts))
    stop = controls.endPts[count - 1] + 1
    original = [[] for _ in range(stop)]
    for width, shift, master in zip(widths, left, zip(*map(masters, points[:stop])), strict=True):
        xs = [p[0] for p in master]
        center = (max(xs) + min(xs)) / 2
        first = 0
        for index, last in enumerate(controls.endPts[:count]):
            lo, hi = min(xs[first:last+1]), max(xs[first:last+1])
            for i in range(first, last+1):
                x, y = master[i]
                move = width if x > center else 0
                if lead == "ㅃ" and index == 2:
                    move = round(width / 2)
                if lead in "ㄱㅋ" and not controls.flags[i] & 1:
                    # The first handle follows its upright. The others
                    # spread with the distance from the foot to the stem.
                    upright = x > center and any(xs[j] == x and controls.flags[j] & 1
                                                for j in range(first, last+1))
                    move = width if upright else round(width * (x - lo) / (hi - lo))
                original[i].append((x + shift - move, y))
            first = last + 1
    for i, ((x, y), *rest) in enumerate(original):
        points[i] = ((x, y), *((round(u-x, 9), round(v-y, 9)) for u, v in rest))


def upper_adjustments(cmap, generated):
    """Read per-master proportion edits in release syllables."""
    edits = {}
    with (HERE / "upper-adjustments.csv").open(encoding="utf-8", newline="") as file:
        rows = csv.reader(file)
        assert next(rows) == ["glyph", "contours", "axis", "points", "300", "400", "700", "900"]
        for char, paths, axis, selector, *values in rows:
            cp = ord(char)
            assert 0xAC00 <= cp <= 0xD7A3 and cmap[cp] not in generated
            shifts = tuple(map(float, values))
            assert len(shifts) == 4 and 0 < max(map(abs, shifts)) <= 90
            assert shifts[0].is_integer()
            edits.setdefault(cmap[cp], []).append((paths, "xy".index(axis), selector, shifts))
    return edits


def upper_points(cp, ends, coords, edits):
    # Select edges on the unchanged Light coordinates before reversing any
    # edits. Only explicit final.* rows can refer to a final contour.
    lead, stop = boundaries(cp, len(ends))
    seen = set()
    for paths, axis, selector, shifts in edits:
        if paths.startswith("final."):
            _, _, final = jamo(cp)
            indices = [stop + int(i) for i in paths.split(".")[1:]]
            if final in FINAL_TICK:
                # Lower the bar and shoulders inside the same final. The
                # narrower ㄴ and ㄹ of clusters have independent contours.
                tick = FINAL_TICK[final]
                assert all(j - stop in (0, 1, 2, tick) for j in indices), chr(cp)
                if axis == 1:
                    limit = 20 if chr(cp) == "웇" else 14
                    assert -limit <= min(shifts) and max(shifts) <= .5, (chr(cp), shifts)
                else:
                    assert all(j - stop < 2 for j in indices)
            else:
                assert final in "ㅅㅆㄱㄲ"
            # IUP can change the inferred X of a curve point by half a
            # unit when Glyphs rewrites the deltas after vertical scaling.
            assert max(map(abs, shifts)) <= (56 if axis == 1 else .5)
            if axis == 0:
                assert shifts[0] == 0
            assert all(stop <= j < len(ends) for j in indices)
        else:
            indices = range(lead) if paths == "initial" else list(map(int, paths.split(".")))
            assert all(0 <= j < stop for j in indices)
        for j in indices:
            start = ends[j-1] + 1 if j else 0
            span = range(start, ends[j] + 1)
            if selector == "all":
                selected = span
            elif selector.endswith(("min", "max")):
                extreme = min if selector.endswith("min") else max
                limit = extreme(coords[i][axis] for i in span)
                selected = [i for i in span
                            if (coords[i][axis] == limit) != selector.startswith("except-")]
            else:
                selected = [start + int(k) for k in selector.split(".")]
            assert selected
            for i in selected:
                assert i in span and (i, axis) not in seen
                seen.add((i, axis))
                yield i, axis, shifts


def check_exported_curves(cp, name, controls, points):
    """Measure the actual outline before reversing edits for the release comparison."""
    contours = []
    start = 0
    for end in controls.endPts:
        contours.append([(controls.flags[i] & 1, points[i]) for i in range(start, end + 1)])
        start = end + 1
    if 0xAC00 <= cp <= 0xD7A3:
        lead, _, final = jamo(cp)
        start, end = boundaries(cp, len(contours))
        if lead in BRANCHES:
            check_branches(lead, contours[:start], name, initial=True)
        if final in BRANCHES:
            check_branches(final, contours[end:], name)
    elif cp == ord("㈜"):
        check_branches("ㅈ", contours[2:5], name)
    else:
        check_branches(chr(cp), contours, name)


def glyph_data(font, name, offset=None, placement=None, cp=None, expansion=None,
               stems=None, bars=None, baseline=None, tops=None, upper_edits=None):
    """Compare trajectories up to contour reordering and start rotation."""
    glyf = font["glyf"]
    glyph = glyf[name]
    coords, controls = glyf._getCoordinatesAndControls(name, font["hmtx"].metrics)
    deltas = {}
    for variation in font["gvar"].variations[name]:
        variation.calcInferredDeltas(coords, controls.endPts)
        region = variation.axes["wght"]
        assert region not in deltas
        # Equivalent IUP segments can differ at floating-point precision.
        deltas[region] = [(round(x, 9), round(y, 9)) for x, y in variation.coordinates]
    regions = sorted(deltas)
    # Check curve handles in the exported coordinates. Reversing height
    # offsets for the release comparison can distort the handles.
    if cp is not None and restyled(cp) and not glyph.isComposite():
        exported = list(zip(coords, *(deltas[r] for r in regions), strict=True))
        check_exported_curves(cp, name, controls, exported)

    def undo_point(i, axis, shifts):
        point = list(coords[i])
        point[axis] -= int(shifts[0])
        coords[i] = tuple(point)
        for region, shift in zip(regions, shifts[1:], strict=True):
            delta = list(deltas[region][i])
            delta[axis] = round(delta[axis] + shifts[0] - shift, 9)
            deltas[region][i] = tuple(delta)

    def undo(begin, end, axis, shifts, top_only=False):
        # Undo only the listed component motion, after IUP. gvar stores
        # each peak relative to Light. Phantom points are left untouched.
        assert 0 <= begin < end <= glyph.numberOfContours, name
        start = controls.endPts[begin - 1] + 1 if begin else 0
        indices = range(start, controls.endPts[end - 1] + 1)
        if top_only:
            assert axis == 1 and len(indices) == 4
            top = max(coords[i][1] for i in indices)
            indices = [i for i in indices if coords[i][1] == top]
            assert len(indices) == 2
        for i in indices:
            undo_point(i, axis, shifts)

    metrics = font["hmtx"][name]
    # Compare the standalone jamo with the release after undoing the
    # bar translation (including the buried end) and exposed extension.
    if cp == ord("ㅎ"):
        undo(0, 2, 1, (6, 0, -11, -25))
        undo(1, 2, 1, (1, 8, 23, 41), top_only=True)
        undo(2, 4, 1, (0, 0, 0, -12))
    elif cp == ord("ㅊ"):
        undo(2, 4, 1, (0, 1, 9, 19))
        undo(3, 4, 1, (0, 4, 5, 1), top_only=True)
    elif cp in (ord("ㄶ"), ord("ㅀ")):
        end = glyph.numberOfContours
        undo(end-1, end, 1, (5, 8, 13, 13), top_only=True)
    if upper_edits:
        assert glyph.xMin == metrics[1]
        selected = list(upper_points(cp, controls.endPts, coords, upper_edits))
        for i, axis, shifts in selected:
            undo_point(i, axis, shifts)
        metrics = metrics[0], min(x for x, _ in coords[:-4])
    if baseline:
        _, end = boundaries(cp, glyph.numberOfContours)
        upper, final = zip(*baseline, strict=True)
        undo(0, end, 1, upper)
        undo(end, glyph.numberOfContours, 1, final)
    if offset:
        count, shifts = offset
        undo(glyph.numberOfContours - count, glyph.numberOfContours, 0, shifts)
    if placement:
        place_cp, role, shifts = placement
        start, end = boundaries(place_cp, glyph.numberOfContours)
        if role in ("initial", "initial+stem"):
            undo(0, start, 1, shifts)
            if role == "initial+stem":
                # The tip of ㅗ follows ㅆ upwards to keep the joint closed.
                undo(start, start + 1, 1, tuple(max(0, d) for d in shifts), top_only=True)
        elif role == "initial-x":
            undo(0, start, 0, shifts)
        else:
            undo(end, glyph.numberOfContours, 1, shifts)
    points = list(zip(coords, *(deltas[r] for r in regions), strict=True))
    if tops:
        undo_spacing(points, controls, cp, tops, undo_tops)
    if bars:
        undo_spacing(points, controls, cp, bars, undo_bars)
    if stems:
        undo_spacing(points, controls, cp, stems, undo_stems)
    if expansion:
        undo_initial(points, controls, expansion)
        metrics = (metrics[0], metrics[1] + expansion[2][0])
    if glyph.isComposite():
        shape = [c.getComponentInfo() for c in glyph.components], points[:-4]
    else:
        contours = []
        start = 0
        for end in controls.endPts:
            ring = [(controls.flags[i] & 1, points[i]) for i in range(start, end + 1)]
            contours.append(min(ring[i:] + ring[:i] for i in range(len(ring))))
            start = end + 1
        shape = sorted(contours)
    return metrics, regions, points[-4:], shape


def substitutions(font):
    table = font["GSUB"].table
    result = {}
    for record in table.FeatureList.FeatureRecord:
        mappings = {}
        for index in record.Feature.LookupListIndex:
            for sub in table.LookupList.Lookup[index].SubTable:
                mappings.update(sub.alternates if hasattr(sub, "alternates") else sub.mapping)
        result[record.FeatureTag] = mappings
    return result


def kerning(font):
    store = font["GDEF"].table.VarStore
    regions = sorted((r.VarRegionAxis[0].StartCoord, r.VarRegionAxis[0].PeakCoord,
                      r.VarRegionAxis[0].EndCoord) for r in store.VarRegionList.Region)
    masters = [VarStoreInstancer(store, font["fvar"].axes, {"wght": w})
               for w in [0] + [r[1] for r in regions]]

    def advances(value):
        device = getattr(value, "XAdvDevice", None)
        if device is None:
            return (value.XAdvance,) * len(masters)
        index = (device.StartSize << 16) | device.EndSize
        return tuple(value.XAdvance + m[index] for m in masters)

    # Expand both explicit pairs and classes. Each lookup uses the first
    # matching subtable, so a zero-valued exception still takes precedence.
    result = {}
    for lookup in font["GPOS"].table.LookupList.Lookup:
        pairs = {}
        for sub in lookup.SubTable:
            if sub.Format == 1:
                for left, pair_set in zip(sub.Coverage.glyphs, sub.PairSet):
                    for record in pair_set.PairValueRecord:
                        pairs.setdefault((left, record.SecondGlyph), advances(record.Value1))
            else:
                assert sub.Format == 2
                for left in sub.Coverage.glyphs:
                    row = sub.Class1Record[sub.ClassDef1.classDefs.get(left, 0)]
                    assert not any(advances(row.Class2Record[0].Value1))
                    for right, index in sub.ClassDef2.classDefs.items():
                        pairs.setdefault((left, right), advances(row.Class2Record[index].Value1))
        for pair, values in pairs.items():
            if any(values):
                assert pair not in result
                result[pair] = values
    return regions, result


def instances(font):
    return [(i.coordinates, font["name"].getDebugName(i.subfamilyNameID),
             font["name"].getDebugName(i.postscriptNameID)) for i in font["fvar"].instances]


def check_components(source, cmap, generated):
    from GlyphsApp import Glyphs, GSOFFCURVE

    syllables = {int(g.unicode, 16): g for g in source.glyphs
                 if g.unicode and 0xAC00 <= int(g.unicode, 16) <= 0xD7A3}
    assert syllables.keys() == {cp for cp in cmap if 0xAC00 <= cp <= 0xD7A3}
    parts = {g.name: g for g in source.glyphs if g.name.startswith("_part.")}
    used = set()
    for cp, glyph in syllables.items():
        assert ("신규 조합" in set(map(str, glyph.tags))) == (cmap[cp] in generated), glyph.name
        initial, remainder = divmod(cp - 0xAC00, 588)
        medial, final = divmod(remainder, 28)
        jamo = [0x1100 + initial, 0x1161 + medial]
        if final:
            jamo.append(0x11A7 + final)
        expected = ["_part." + Glyphs.niceGlyphName(f"uni{j:04X}") for j in jamo]
        assert glyph.mastersCompatible and glyph.export, glyph.name
        for master in source.masters:
            layer = glyph.layers[master.id]
            assert not layer.paths and len(layer.components) == len(expected), glyph.name
            for component, prefix in zip(layer.components, expected):
                name = component.componentName
                assert name == prefix or name.startswith(prefix + "."), glyph.name
                assert not parts[name].export
                used.add(name)
    assert parts.keys() == used
    # Compare the upright to the diagonal cut in the unscaled part.
    # A component may be compressed in X without changing Y.
    heavy = {m.id for m in source.masters if m.axes[0] >= 700}
    assert len(heavy) == 2
    for name, part in parts.items():
        if not name.startswith(("_part.ssangsios", "_part.ssangcieuc")):
            continue
        for layer in part.layers:
            if layer.associatedMasterId not in heavy:
                continue
            for path in list(layer.paths)[:4]:
                points = sorted((n.y, n.x) for n in path.nodes if n.type != GSOFFCURVE)
                (y, x), (v, u), *cap = points
                xs = [a for _, a in cap]
                stem = max(xs) - min(xs)
                assert stem >= .89 * hypot(u-x, v-y), (name, layer.name, stem)
    smart = sum(len(g.axes) > 0 for g in parts.values())
    print(f"Checked {len(syllables)} syllables and {len(parts)} components ({smart} smart).")


def check_new_glyph(original, build, name, cp):
    # The release only supplies width data for these slots. Check that the
    # new contours are non-degenerate at each peak of the local wght regions.
    reference = glyph_data(original, name)
    metrics, regions, phantom, contours = glyph_data(build, name, cp=cp)
    assert metrics[0] == reference[0][0], name
    assert regions == reference[1], name
    for point, empty_point in zip(phantom, reference[2], strict=True):
        assert point[1:] == empty_point[1:], name
    assert len(contours) >= 3, name
    for contour in contours:
        assert any(on_curve for on_curve, _ in contour), name
        for peak in range(len(regions) + 1):
            xy = []
            for _, trajectory in contour:
                x, y = trajectory[0]
                dx, dy = trajectory[peak] if peak else (0, 0)
                xy.append((x + dx, y + dy))
            xs, ys = zip(*xy)
            assert min(xs) < max(xs) and min(ys) < max(ys), name


def main():
    original, build = TTFont(REFERENCE), TTFont(BUILD)
    cmap = original.getBestCmap()
    generated = {cmap[cp] for cp in range(0xAC00, 0xD7A4)
                 if not original["glyf"][cmap[cp]].numberOfContours}
    assert len(generated) == 8504
    tops = initial_tops(cmap, generated)
    upper = upper_adjustments(cmap, generated)
    offsets = final_offsets(cmap, generated)
    positions = curve_positions(cmap, generated)
    widths = initial_widths(cmap, generated)
    stems = component_shifts("stem-spacing.csv", ("center", "edge", "upright", "stem", "bar"),
                             spaced_stems, cmap, generated)
    bars = component_shifts("bar-spacing.csv", ("middle", "bottom", "vowel"),
                            lambda cp: stacked_bars(cp) or three_bars(cp), cmap, generated)
    baselines = component_shifts("baseline-offsets.csv", ("upper", "final"),
                                 lambda cp: jamo(cp)[2] != "-", cmap, generated)
    check_double_stems(original, build, cmap, generated)
    check_ddye_widths(build, cmap)
    check_matching_initials(build, cmap)
    check_jjye_widths(original, build, cmap)
    check_e_ye_arms(build, cmap)
    check_sswae(build, cmap)
    check_initial_tops(build, cmap)
    check_release_finals(original, build, cmap, generated)
    check_upper_families(build, cmap)
    check_bars(build, cmap)
    check_stems(build, cmap)
    codes = {name: cp for cp, name in cmap.items()}
    assert build.getBestCmap() == cmap
    if "Font" in globals():
        check_components(globals()["Font"], cmap, generated)
    assert set(build.getGlyphOrder()) == set(original.getGlyphOrder())
    assert build["head"].unitsPerEm == original["head"].unitsPerEm
    assert "avar" not in build and "HVAR" not in build
    assert [vars(a) for a in build["fvar"].axes] == [vars(a) for a in original["fvar"].axes]
    assert instances(build) == [
        (axes, style, ps.replace("SUITEVariable-", "SuifiteHangul-"))
        for axes, style, ps in instances(original)
    ]
    check_bend(build, cmap)
    check_jya_spacing(build, cmap)
    for name in build.getGlyphOrder():
        if name in generated:
            check_new_glyph(original, build, name, codes[name])
        else:
            before = glyph_data(original, name)
            cp = codes.get(name, 0)
            expansion = widths.get(name)
            redraw = expansion and jamo(cp)[0] in "ㅅㅆㅈㅉㅊ"
            after = glyph_data(build, name, offsets.get(name), positions.get(name),
                               cp=cp, expansion=None if redraw else expansion,
                               stems=stems.get(name), bars=bars.get(name),
                               baseline=baselines.get(name), tops=tops.get(name),
                               upper_edits=upper.get(name))
            if expansion and jamo(cp)[0] in "ㄱㅋ":
                before = rounded_giyeok(before, after, name)
            if restyled(cp):
                check_redraw(before, after, cp, name, expansion if redraw else None)
            else:
                assert after == before, name
    assert substitutions(build) == substitutions(original)
    pairs = kerning(build)
    assert pairs == kerning(original)
    print(f"Checked {len(build.getGlyphOrder()) - len(generated)} original glyphs, "
          f"{len(offsets)} final offsets, {len(positions)} curve placements, "
          f"{len(widths)} initial widths, {len(tops)} initial tops, {len(stems)} stem, {len(bars)} bar and "
          f"{len(baselines)} baseline adjustments, {len(upper)} upper adjustments, "
          f"{len(pairs[1])} kerning pairs and {len(substitutions(build))} substitution features. "
          f"Checked {len(generated)} newly composed syllables.")


if __name__ == "__main__":
    main()
