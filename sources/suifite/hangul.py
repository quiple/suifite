"""Fit the four edited SUITE masters and two additional extremes to Outfit's wght axis."""

import sys
from copy import copy, deepcopy
from math import ceil, hypot

import pathops
from fontTools.misc.roundTools import otRound
from fontTools.ttLib.tables.TupleVariation import TupleVariation
from fontTools.ttLib.tables._g_l_y_f import GlyphCoordinates

from paths import HERE
from curves import fit_curves
from joins import caps, fit_caps, fit_joins, join_groups

sys.path.insert(1, str(HERE.parent))
from verify import boundaries, jamo, medial_layout

# Suifite weight, uniform scale, rise in 1000 UPM, tracking per side.
# Match SUITE's shared Hangul relative to H, O, x and digits at the same
# user weight. The four interior outlines come from 300, 400, 700, 900.
FIT = (
    (100, .951, -10,  5),
    (210, .949,  -1, 10),
    (280, .948,   2, 11),
    (450, .949,   7, 12),
    (710, .940,  15, 17),
    (900, .933,  20, 26),
)


def is_hangul(cp):
    return 0xAC00 <= cp <= 0xD7A3 or 0x3131 <= cp <= 0x3163 or cp == 0x321C


def hangul_advance(weight):
    """A shared linear advance of 815 units at Thin and 847 at Black."""
    return 815 + otRound((weight-100)/25)


def space_hangul(points, weight, default):
    """Center the existing ink. Advance interpolation is independent of the ink."""
    left, right, top, bottom = points[-4:]
    change = hangul_advance(weight) - (right[0]-left[0])
    points.translate((otRound(change/2), 0))
    # Keep the advance constant for the outline tuples. The two full-axis
    # ramps in rebase.py move the right phantom point without rounding at
    # the intermediate design locations.
    points[-4:] = [left, (left[0]+hangul_advance(default), right[1]), top, bottom]


def masters(font, name):
    """Return absolute points and advances at the actual gvar peaks."""
    points, controls = font["glyf"]._getCoordinatesAndControls(name, font["hmtx"].metrics)
    variations = sorted(font["gvar"].variations[name], key=lambda v: v.axes["wght"][1])
    assert not font["glyf"][name].isComposite()
    result = [(list(points[:-4]), points[-3][0] - points[-4][0])]
    for var in variations:
        var = deepcopy(var)
        var.calcInferredDeltas(points, controls.endPts)
        coords = [(x + dx, y + dy) for (x, y), (dx, dy) in zip(points, var.coordinates)]
        result.append((coords[:-4], coords[-3][0] - coords[-4][0]))
    return result


def round_shape(contour, dx, dy):
    """Move the counter and exterior in opposite directions, keeping the centre."""
    xx, yy = zip(*contour)
    cx, cy = (min(xx) + max(xx)) / 2, (min(yy) + max(yy)) / 2
    cross = sum(u*y - v*x for (u, v), (x, y) in zip(contour[-1:] + contour[:-1], contour))
    sign = 1 if cross > 0 else -1
    sx, sy = sign * dx / (max(xx) - cx), sign * dy / (max(yy) - cy)
    return [(x + sx*(x-cx), y + sy*(y-cy)) for x, y in contour]


BRANCH = ('100011110001', '100011110001'*2, '1000111111110001', '10001111110001')


def branches(p, inset_ratio=.22):
    # The two sides of a ㅅ arm have corresponding quadratic controls.
    # Retain the centre curve, the angle of the cut and the shared vertical.
    result = list(p)
    for i in range(12 if len(p) == 24 else 5):
        j = len(p) - i - 1
        x, y = p[i]
        a, b = p[j]
        result[i] = (x + inset_ratio*(a-x), y + inset_ratio*(b-y))
        result[j] = (a - inset_ratio*(a-x), b - inset_ratio*(b-y))
    if len(p) == 24:
        return result
    lo, hi = sorted([p[4][0], p[-5][0]])
    for i in range(4, len(p)-4):
        x, y = p[i]
        result[i] = x + (inset_ratio if x == lo else -inset_ratio)*(hi-lo), y
    return result


def inset(p, flags, dx, dy, miter_floor=.75):
    """Offset the two adjacent edges. Leave the end cuts of straight stems long."""
    n = len(p)
    normals = []
    for i, (x, y) in enumerate(p):
        a, b = p[i-1]
        u, v = x-a, y-b
        length = hypot(u, v)
        if length < .001:
            normals.append((0, 0))
            continue
        normals.append((v / length, -u / length))
    out = []
    for i, (x, y) in enumerate(p):
        j = (i+1) % n
        a, b = normals[i]
        u, v = normals[j]
        m = max(miter_floor, 1 + a*u + b*v)
        sx, sy = (a+u) / m, (b+v) / m
        if dx > 0 and '0' not in flags:
            # On narrow stroke ends preserve the original reach into the
            # crossing bar. A rectangular counter has the other winding.
            for fi in (i, j):
                ax, ay = normals[fi]
                bx, by = normals[fi-1]
                cx, cy = normals[(fi+1) % n]
                length = hypot(p[fi][0]-p[fi-1][0], p[fi][1]-p[fi-1][1])
                if length < 80 and bx*cx + by*cy < -.95 and bx*ay - by*ax < 0:
                    if abs(ax) > .95:
                        sx = 0
                    else:
                        sy = 0
        out.append((x + sx*dx, y + sy*dy))
    return out


def connect(parts):
    # The source keeps joins as overlapping strokes. A short end can stop
    # inside a crossing bar by only one unit. Carry it into the thinner bar,
    # preserving flush corners without bridging open gaps between letters.
    bars = []
    for index, (p, thin_points, flags) in enumerate(parts):
        if flags != '1111':
            continue
        for axis in (0, 1):
            lo = min(v[axis] for v in p)
            hi = max(v[axis] for v in p)
            if hi-lo < 80:
                a = min(v[1-axis] for v in p)
                b = max(v[1-axis] for v in p)
                if b-a > 85:
                    axis_lo = min(v[axis] for v in thin_points)
                    axis_hi = max(v[axis] for v in thin_points)
                    bars.append((index, axis, lo, hi, a, b, axis_lo, axis_hi))
    # Both ㅋ and ㅌ can have a vertical in a six-node corner outline.
    for index, (p, fitted, flags) in enumerate(parts):
        if flags != '111111':
            continue
        if p[2][0] == p[3][0] and p[3][1] < p[4][1]+1 and p[3][0] > p[4][0]:
            bars.append((index, 0, p[4][0], p[3][0], p[3][1], p[5][1], fitted[4][0], fitted[3][0]))
        elif (p[3][0] == p[4][0] and p[4][1] == p[5][1]
              and p[3][1] > p[4][1] and p[4][0] > p[5][0]):
            bars.append((index, 0, p[5][0], p[4][0], p[4][1], p[3][1], fitted[5][0], fitted[4][0]))
    for index, (p, q, flags) in enumerate(parts):
        for i, pt in enumerate(p):
            if flags[i] != '1' or flags[i-1] != '1':
                continue
            for j, axis, lo, hi, a, b, bot, top in bars:
                level = pt[axis]
                if index == j or level != p[i-1][axis] or not lo <= level <= hi:
                    continue
                u, v = sorted((pt[1-axis], p[i-1][1-axis]))
                if v-u > 80 or min(v, b)-max(u, a) < .55*(v-u):
                    continue
                # Median of the overlap, clamped to the stroke's interior.
                dest = min(top-6, max(bot+6, level))
                for k in (i-1, i):
                    xy = list(q[k])
                    xy[axis] = dest
                    q[k] = tuple(xy)
                # Align the long crossbar's end with the stem at an L join.
                for edge, start in ((u, a), (v, b)):
                    if abs(edge - start) > 5:
                        continue
                    pos = (min if edge == u else max)(q[i][1-axis], q[i-1][1-axis])
                    other, fitted, _ = parts[j]
                    for h, xy in enumerate(other):
                        if abs(xy[1-axis] - start) < 2:
                            point = list(fitted[h])
                            point[1-axis] = pos
                            fitted[h] = tuple(point)


def thin(glyph, points, cp):
    """Reduce stroke width locally without negative-axis extrapolation."""
    parts = []
    start = 0
    for end in glyph.endPtsOfContours:
        p = points[start:end+1]
        flags = ''.join('1' if t & 1 else '0' for t in glyph.flags[start:end+1])
        if flags.startswith('0'):
            contour = round_shape(p, 11, 11.3)
        elif flags in BRANCH:
            contour = branches(p)
        else:
            contour = inset(p, flags, 12.5, 10.5)
        parts.append((p, contour, flags))
        start = end + 1
    if cp >= 0xAC00:
        i, j = boundaries(cp, len(parts))
        connect(parts[:i])
        connect(parts[i:j])
        connect(parts[j:])
    else:
        connect(parts)
    return [point for _, contour, _ in parts for point in contour]


def straight_stems(glyph, light, start, stop):
    """Pair the two sides of a stem, including the inside walls of ㅁ and ㅂ."""
    left, right = [], []
    for index in range(start, stop):
        first = glyph.endPtsOfContours[index-1]+1 if index else 0
        last = glyph.endPtsOfContours[index]
        if not all(flag & 1 for flag in glyph.flags[first:last+1]):
            continue
        edges = [(j-1 if j > first else last, j) for j in range(first, last+1)]
        counter = sum(light[a][0]*light[b][1]-light[b][0]*light[a][1] for a, b in edges) > 0
        for a, b in edges:
            x, y = light[a]
            u, v = light[b]
            if x == u and abs(v-y) >= 40:
                side = left if y < v else right
                side.append((x, min(y, v), max(y, v), index, counter, a))
    for x, lo, hi, i, hole, a in left:
        for r, bottom, top, j, other, b in right:
            if i != j and hole == other:
                continue
            if 40 <= r-x <= 72 and min(top, hi)-max(bottom, lo) >= 40:
                yield a, b


def horizontal_bars(glyph, light, start, stop):
    """Find the upper and lower edges of each straight bar in SUITE Light."""
    upper, lower = [], []
    for contour in range(start, stop):
        first = glyph.endPtsOfContours[contour-1]+1 if contour else 0
        last = glyph.endPtsOfContours[contour]
        if not all(t & 1 for t in glyph.flags[first:last+1]):
            continue
        edges = [(i-1 if i > first else last, i) for i in range(first, last+1)]
        counter = sum(light[a][0]*light[b][1]-light[b][0]*light[a][1] for a, b in edges) > 0
        for a, b in edges:
            x, y = light[a]
            u, v = light[b]
            # Ignore short ends of uprights (at most 72 units). Some ㅌ
            # bars are slightly tapered in the source, especially in 깥.
            if abs(x-u) < 84 or abs(y-v) > 16:
                continue
            side = upper if x < u else lower
            side.append((min(x, u), max(x, u), (y+v)/2, contour, counter, (a, b)))
    for left, right, top, i, hole, a in upper:
        for lo, hi, bottom, j, other, b in lower:
            # The inside edge of ㅁ or ㅂ lies on a separate counter.
            if i != j and hole == other:
                continue
            if 30 <= top-bottom <= 76 and min(right, hi)-max(left, lo) >= 84:
                yield a, b


def balance_thin_lines(glyph, cuts, layers):
    """Use Outfit's 28–29 unit E and H bars as the Thin reference."""
    thin, light = layers[0][0], layers[1][0]
    for first, stop in zip(cuts, cuts[1:]):
        if first == stop:
            continue
        start = glyph.endPtsOfContours[first-1]+1 if first else 0
        end = glyph.endPtsOfContours[stop-1]+1
        ys = [y for _, y in thin[start:end]]
        low, high = min(ys), max(ys)
        # A few vowel feet have non-parallel sides in the source (똠, 쒜).
        for k in range(first, stop):
            i = glyph.endPtsOfContours[k-1]+1 if k else 0
            last = glyph.endPtsOfContours[k]+1
            if last-i != 4:
                continue
            xs, ys = zip(*light[i:last])
            if max(ys)-min(ys) >= 80 and max(xs)-min(xs) <= 72 and len(set(xs)) > 2:
                center = sum(x for x, _ in thin[i:last])/4
                for j in range(i, last):
                    x, y = thin[j]
                    thin[j] = otRound(center) + (16 if x > center else -16), y
        for upper, lower in horizontal_bars(glyph, light, first, stop):
            a, b = (thin[i][1] for i in upper)
            c, d = (thin[i][1] for i in lower)
            height = 29 if (a+b-c-d)/2 > 28.5 else 28
            # Keep outer edges and baselines fixed. Move interior edges
            # about their centre unless the preceding jamo is very close.
            top = otRound((a+b+c+d)/4 + height/2)
            if min(c, d) == low and (max(a, b) != high or stop == glyph.numberOfContours):
                top = low + height
            elif max(a, b) == high:
                top = high
            elif first and top > max(a, b):
                above = min(y for _, y in thin[:start])
                if 0 < above-max(a, b) <= 5:
                    top = max(a, b)
            if high-low >= height:
                top = min(high, max(low+height, top))
            for edge, y in ((upper, top), (lower, top-height)):
                for i in edge:
                    thin[i] = thin[i][0], y


def balance_stems(cp, glyph, layers):
    """Optical bounds in 1000 UPM for straight uprights at the two new extremes."""
    n = glyph.numberOfContours
    cuts = (0, *boundaries(cp, n), n) if cp >= 0xAC00 else (0, n)
    light = layers[1][0]
    for first, stop in zip(cuts, cuts[1:]):
        pairs = list(straight_stems(glyph, light, first, stop))
        if not pairs:
            continue
        start = glyph.endPtsOfContours[first-1]+1 if first else 0
        end = glyph.endPtsOfContours[stop-1]+1
        for index in (0, -1):
            points = layers[index][0]
            moves = {}
            leftmost = min(x for x, _ in points[start:end])
            rightmost = max(x for x, _ in points[start:end])
            for a, b in pairs:
                left, right = points[a][0], points[b][0]
                width = right-left
                if index == 0:
                    # Retain one unit of optical variation around Outfit H/I.
                    if 31 <= width <= 33:
                        continue
                    goal = 32
                else:
                    # The most compressed uprights have less room than the
                    # typical 170-unit Black stroke. Limit the gain at each side.
                    if width >= 136:
                        continue
                    goal = min(width+16, 136)
                dx = (goal-width)//2
                # Preserve the outside edge for small adjustments. Re-center
                # larger changes, especially the narrow stems in ㅃ.
                if index == 0 and 29 <= width <= 36:
                    if left == leftmost:
                        dx = 0
                    if right == rightmost:
                        dx = goal-width
                moves[left], moves[right] = -dx, goal-width-dx
            if not moves:
                continue
            if index == -1:
                # Protect even narrow counters between parallel stems. Two
                # facing edges can each consume at most half the spare gap.
                for a, b in pairs:
                    left, right = points[a][0], points[b][0]
                    for x, step in moves.items():
                        gap = left-x if step > 0 else x-right
                        if gap > 0:
                            limit = min(gap//5, max(0, (gap-16)//2))
                            moves[x] = min(step, limit) if step > 0 else max(step, -limit)
            # A bar and the outside of an L-shaped corner can be in separate
            # contours. Move their flush ends together, preserving the join.
            # When a short ㅜ or ㅠ meets a final, keep the touching side
            # fixed if a symmetric adjustment would break the contact.
            options = [moves]
            if index == 0:
                move_right, move_left = {}, {}
                for a, b in pairs:
                    left, right = points[a][0], points[b][0]
                    if not 31 <= right-left <= 33:
                        move_right[right] = left+32-right
                        move_left[left] = right-32-left
                options.extend([move_right, move_left])
            for steps in options:
                candidate = points.copy()
                pos = start
                for contour in range(first, stop):
                    limit = glyph.endPtsOfContours[contour]+1
                    if all(flag & 1 for flag in glyph.flags[pos:limit]):
                        for i in range(pos, limit):
                            x, y = points[i]
                            candidate[i] = x+steps.get(x, 0), y
                    pos = limit
                if (topology(glyph, candidate, first, stop) == topology(glyph, points, first, stop)
                        and topology(glyph, candidate, 0, n) == topology(glyph, points, 0, n)):
                    points[start:end] = candidate[start:end]
                    break


RIEUL = "ㄹㄺㄻㄼㄽㄾㄿㅀ"


def rieul_edges(cp, glyph, light):
    """Collect the exposed left edges of every ㄹ, including split bar outlines."""
    n = glyph.numberOfContours
    groups = []
    if cp >= 0xAC00:
        initial, _, final = jamo(cp)
        a, b = boundaries(cp, n)
        if initial == "ㄹ":
            groups.append((0, a))
        if final in RIEUL:
            groups.append((b, n))
    elif chr(cp) in RIEUL:
        groups.append((0, n))
    for first, end in groups:
        # Use the lower upright as the fixed reference. In SUITE Light its
        # inner edge is at least 45 units away, well beyond the bar overhang.
        stem = min((a for a, _ in straight_stems(glyph, light, first, end)),
                   key=lambda idx: light[idx][0])
        start = glyph.endPtsOfContours[first-1]+1 if first else 0
        stop = glyph.endPtsOfContours[end-1]+1
        edge = [idx for idx in range(start, stop) if abs(light[idx][0]-light[stem][0]) <= 16]
        assert len(edge) in (6, 8), (chr(cp), edge)
        yield stem, edge


def align_rieul(cp, glyph, layers):
    for stem, edge in rieul_edges(cp, glyph, layers[1][0]):
        for p, _ in layers:
            for idx in edge:
                p[idx] = p[stem][0], p[idx][1]


def preserve_gaps(parts):
    # Facing stems must leave room for the enclosed white space. Limit the
    # movement of each wall, including the opposing edges in a single ㄹ.
    for axis in (0, 1):
        edges = []
        for i, (source, fitted, flags) in enumerate(parts):
            if '0' in flags:
                continue
            for k, pt in enumerate(source):
                prev = source[k-1]
                delta = pt[1-axis] - prev[1-axis]
                if abs(pt[axis]-prev[axis]) > 2 or abs(delta) < 20:
                    continue
                direction = delta if axis else -delta
                lo, hi = sorted((pt[1-axis], prev[1-axis]))
                edges.append(((pt[axis]+prev[axis])/2, direction, lo, hi, i, k))
        for x, direction, lo, hi, idx, index in edges:
            if direction < 0:
                continue
            for y, other, start, end, j, k in edges:
                gap = y-x
                if other > 0 or gap <= 0 or gap >= 85 or min(end, hi) <= max(start, lo):
                    continue
                limit = min(gap*.18, max(0, (gap-16)/2))
                for i, node, sign in ((idx, index, 1), (j, k, -1)):
                    source, pts, flags = parts[i]
                    for point in (node-1, node):
                        diff = pts[point][axis] - source[point][axis]
                        if sign*diff > limit:
                            pos = list(pts[point])
                            pos[axis] = source[point][axis]+sign*limit
                            pts[point] = tuple(pos)


def outline(glyph, coords, first, end):
    """Resolve stroke overlaps in one jamo or a whole syllable."""
    shape = pathops.Path()
    start = glyph.endPtsOfContours[first-1]+1 if first else 0
    stop = glyph.endPtsOfContours[end-1]+1
    part = copy(glyph)
    part.numberOfContours = end-first
    part.coordinates = GlyphCoordinates(coords[start:stop])
    part.flags = glyph.flags[start:stop]
    part.endPtsOfContours = [v-start for v in glyph.endPtsOfContours[first:end]]
    part.draw(shape.getPen(), None)
    shape.simplify()
    return shape


def topology(glyph, coords, first, end):
    """Count connected shapes and counters after resolving stroke overlaps."""
    shape = outline(glyph, coords, first, end)
    winding = [p.clockwise for p in shape.contours if p.area > 5]
    return len(winding)-sum(winding), sum(winding)


def protect_spacing(glyph, original, fitted, indices, width):
    """Limit ink gain at a tight boundary, not across the entire syllable."""
    n = glyph.numberOfContours
    def scaled(points):
        return place(points, width, *FIT[-1][1:])[0]

    target = topology(glyph, original, 0, n)
    if topology(glyph, scaled(fitted), 0, n) == target:
        return fitted
    # Locate nodes close enough to another jamo to create a new join.
    groups = []
    for first, end in zip(indices, indices[1:]):
        start = glyph.endPtsOfContours[first-1]+1 if first else 0
        boxes = []
        for i in range(first, end):
            stop = glyph.endPtsOfContours[i]+1
            x, y = zip(*original[start:stop])
            boxes.append((min(x), min(y), max(x), max(y)))
            start = stop
        groups.append(boxes)

    factors = []
    for j, (first, end) in enumerate(zip(indices, indices[1:])):
        if first == end:
            continue
        near = [box for k, group in enumerate(groups) if j != k for box in group]
        start = glyph.endPtsOfContours[first-1]+1 if first else 0
        stop = glyph.endPtsOfContours[end-1]+1
        for x, y in original[start:stop]:
            distance = min(max(l-x, x-r, b-y, y-t) for l, b, r, t in near)
            factors.append(min(1, max(0, (distance-32)/55)))
    # Use one factor for both ends of a straight edge. A pointwise
    # correction alone can tip the top of a horizontal stroke.
    first = 0
    for end in glyph.endPtsOfContours:
        if all(flag & 1 for flag in glyph.flags[first:end+1]):
            factors[first:end+1] = [min(factors[first:end+1])]*(end+1-first)
        first = end+1
    for gain in (.6, .3, .1, 0):
        adjusted = []
        for (x, y), (u, v), factor in zip(original, fitted, factors, strict=True):
            f = gain+(1-gain)*factor
            adjusted.append((x+(u-x)*f, y+(v-y)*f))
        candidate = scaled(adjusted)
        if topology(glyph, candidate, 0, n) != target:
            continue
        if all(topology(glyph, candidate, a, b) == topology(glyph, original, a, b)
               for a, b in zip(indices, indices[1:]) if a < b):
            return adjusted
    return original


def protect_black(glyph, original, fitted, cp, width):
    # Back off the local expansion if it closes a channel within a jamo.
    # Keep the existing overlaps between different jamo in SUITE.
    n = glyph.numberOfContours
    indices = [0, n]
    if cp >= 0xAC00:
        indices[1:1] = boundaries(cp, n)
    for first, end in zip(indices, indices[1:]):
        if end <= first:
            continue
        start = glyph.endPtsOfContours[first-1]+1 if first else 0
        stop = glyph.endPtsOfContours[end-1]+1
        target = topology(glyph, original, first, end)
        proposal = fitted[start:stop]
        for fraction in (1, .65, .35, .15, 0):
            if fraction != 1:
                fitted[start:stop] = [(x+(u-x)*fraction, y+(v-y)*fraction)
                                      for (x, y), (u, v) in zip(original[start:stop], proposal)]
            scaled, _ = place(fitted, width, *FIT[-1][1:])
            if topology(glyph, scaled, first, end) == target:
                break
    if cp >= 0xAC00:
        return protect_spacing(glyph, original, fitted, indices, width)
    return fitted


def black(glyph, points, cp, width=874):
    """Add ink at Black locally, respecting small counters and crowded joints."""
    parts = []
    start = 0
    for end in glyph.endPtsOfContours:
        p = points[start:end+1]
        flags = ''.join('1' if t & 1 else '0' for t in glyph.flags[start:end+1])
        if flags.startswith('0'):
            xx, yy = zip(*p)
            contour = round_shape(p, -min(13.5, .135*(max(xx)-min(xx))),
                                 -min(11.5, .135*(max(yy)-min(yy))))
        elif flags in BRANCH:
            contour = branches(p, -.085)
        else:
            contour = inset(p, flags, -13.5, -11.5)
        parts.append((p, contour, flags))
        start = end+1
    preserve_gaps(parts)
    return protect_black(glyph, points, [pt for _, contour, _ in parts for pt in contour], cp, width)


def place(points, width, scale, rise, padding):
    advance = otRound(width*scale) + 2*padding
    dx = (advance - width*scale)/2
    return [(otRound(x*scale + dx), otRound(y*scale + rise)) for x, y in points], advance


def install(font, name, glyph, layers, weights):
    """Encode adjacent linear supports with advances in the phantom points."""
    base, width = layers[0]
    glyph.coordinates = GlyphCoordinates(base)
    glyph.recalcBounds(font["glyf"])
    font["glyf"][name] = glyph
    font["hmtx"][name] = width, glyph.xMin
    variations = []
    peaks = [(w-100)/800 for w in weights] + [1]
    for k, (points, advance) in enumerate(layers[1:]):
        deltas = [(x-a, y-b) for (x, y), (a, b) in zip(points, base, strict=True)]
        deltas.extend([(0, 0), (advance-width, 0), (0, 0), (0, 0)])
        if any(d != (0, 0) for d in deltas):
            variations.append(TupleVariation({"wght": tuple(peaks[k:k+3])}, deltas))
    font["gvar"].variations[name] = variations


def uprights(cp, glyph, light):
    """Find long medial uprights by their width and order at SUITE Light."""
    feet, sides, _ = medial_layout(jamo(cp)[1])
    if not sides:
        return []
    begin, end = boundaries(cp, glyph.numberOfContours)
    boxes = []
    for i in range(begin, end):
        indices = range(glyph.endPtsOfContours[i-1]+1, glyph.endPtsOfContours[i]+1)
        xs = [light[k][0] for k in indices]
        boxes.append((max(xs)-min(xs), min(xs), indices))
    stems = sorted(sorted(boxes, key=lambda v: v[:2])[:feet+sides], key=lambda item: item[1])
    return [indices for _, _, indices in stems[feet:]]


def align(cp, glyph, source, layers):
    # Keep the top of the left upright above even the tallest initial.
    # The shorter feet of compound vowels do not participate in this rule.
    stems = uprights(cp, glyph, source[0][0])
    if not stems:
        return
    lead = boundaries(cp, glyph.numberOfContours)[0] - int(chr(cp) == "껴")
    end = glyph.endPtsOfContours[lead-1]+1
    for layer, ref in ((0, 0), (-1, -1)):
        points = layers[layer][0]
        original = source[ref][0]
        top = max(y for x, y in points[:end])
        for indices in stems:
            high = max(original[i][1] for i in indices)
            top = max(top, max(points[i][1] for i in indices))
            for i in indices:
                if original[i][1] == high:
                    points[i] = (points[i][0], top)


def medial_arms(cp, glyph, light):
    """Find the two horizontal rectangles at Thin, where even short arms are wide."""
    n = glyph.numberOfContours
    start, end = boundaries(cp, n) if cp >= 0xAC00 else (0, n)
    parts = [range(glyph.endPtsOfContours[i-1]+1 if i else 0, glyph.endPtsOfContours[i]+1)
             for i in range(start, end)]

    def height(part):
        ys = [light[i][1] for i in part]
        return max(ys)-min(ys)

    return sorted(parts, key=height)[:2]


def arm_limits(initial, bottom, top):
    """Rightmost inner and outer edges across the full height of an arm."""
    band = pathops.Path()
    band.moveTo(-100, bottom)
    band.lineTo(1000, bottom)
    band.lineTo(1000, top)
    band.lineTo(-100, top)
    band.close()
    clip = pathops.op(initial, band, pathops.PathOp.INTERSECTION)
    # In pathops' counterclockwise result a downward edge faces the white
    # space to its left. Include off-curve controls for a conservative bound.
    inside = 0
    for contour in clip.contours:
        for op, pts in contour.segments:
            if op == "closePath":
                continue
            # Ignore a one-unit slope along a long horizontal (e.g. ㅌ).
            if op != "moveTo" and prev[1]-pts[-1][1] > .01*abs(prev[0]-pts[-1][0]):
                inside = max(inside, prev[0], *(x for x, _ in pts))
            prev = pts[-1]
    return ceil(inside), ceil(clip.bounds[2]) if clip.area else 0


def match_arms(cp, glyph, layers):
    """Keep both ends coincident in x at every peak and throughout interpolation."""
    initial, vowel, _ = jamo(cp) if cp >= 0xAC00 else ("-", chr(cp), "-")
    if vowel not in "ㅕㅖ":
        return
    lead = 0 if initial == "-" else boundaries(cp, glyph.numberOfContours)[0] - int(chr(cp) == "껴")
    arms = medial_arms(cp, glyph, layers[0][0])
    for (weight, *_), (p, _) in zip(FIT, layers, strict=True):
        shape = outline(glyph, p, 0, lead) if lead else None
        limits = []
        for arm in arms:
            ys = [p[i][1] for i in arm]
            # The lower arm of 껴 has a tapered end in the light masters.
            if len(set(ys)) > 2:
                for i in arm:
                    x, y = p[i]
                    p[i] = x, max(ys) if y == max(ys) else min(ys)
            limits.append(arm_limits(shape, min(ys), max(ys)) if lead else (0, 0))
        inside, outside = zip(*limits)
        tip = max(min(p[i][0] for i in arm) for arm in arms)
        if weight <= 280 and initial in "ㄱㄲㅋ":
            tip = max(tip, max(outside)+{100: 18, 210: 16, 280: 14}[weight])
        if initial in "ㅁㅂㅃㅇ" or (initial == "ㅎ" and vowel == "ㅖ"):
            tip = min(tip, min(outside)-8)
        tip = max(tip, max(inside)+3)
        join = max(p[i][0] for arm in arms for i in arm)
        for arm in arms:
            left = min(p[i][0] for i in arm)
            for i in arm:
                x, y = p[i]
                p[i] = (tip if x == left else join, y)


def add_hangul(font, suite, name):
    source = masters(suite, name)
    glyph = suite["glyf"][name]
    light, width = source[0]
    cp = int(name[3:], 16)
    layers = [(thin(glyph, light, cp), width)] + source
    heavy, advance = source[-1]
    layers.append((black(glyph, heavy, cp, advance), advance))
    if cp >= 0xAC00:
        align(cp, glyph, source, layers)
    fitted = [place(p, width, scale, rise, pad)
              for (p, width), (_, scale, rise, pad) in zip(layers, FIT, strict=True)]
    balance_stems(cp, glyph, fitted)
    align_rieul(cp, glyph, fitted)
    n = glyph.numberOfContours
    cuts = (0, *boundaries(cp, n), n) if cp >= 0xAC00 else (0, n)
    fit_joins(glyph, cuts, fitted[1:-1], thin=fitted[0][0], black=fitted[-1][0])
    balance_thin_lines(glyph, cuts, fitted)
    thin_points = fitted[0][0]
    letters = jamo(cp) if cp >= 0xAC00 else chr(cp)
    for letter, a, b in zip(letters, cuts, cuts[1:]):
        # In 깖 and 깗 a ㄲ shoulder has the same point flags as a ㅅ arm.
        fit_curves(glyph, thin_points, a, b, () if letter in "ㄱㄲㅋ" else BRANCH)
    # Re-seat the ends in the resized bars without changing other masters.
    for parts, edges in join_groups(glyph, cuts, fitted[1][0]):
        fit_caps(thin_points, caps(parts, edges, fitted[1][0]))
    match_arms(cp, glyph, fitted)
    install(font, name, glyph, fitted, [w for w, *_ in FIT])
