"""Fit the four edited SUITE masters and two additional extremes to Outfit's wght axis."""

import sys
from copy import copy, deepcopy
from math import hypot

import pathops
from fontTools.misc.roundTools import otRound
from fontTools.ttLib.tables.TupleVariation import TupleVariation
from fontTools.ttLib.tables._g_l_y_f import GlyphCoordinates

from paths import HERE

sys.path.insert(1, str(HERE.parent))
from verify import boundaries, jamo, medial_layout

# Suifite weight, uniform scale, rise in 1000 UPM, tracking per side.
# Match SUITE's shared Hangul relative to H, O, x and digits at the same
# user weight. The four interior outlines come from 300, 400, 700, 900.
FIT = (
    (100, .951, -10,  9),
    (210, .949,  -1, 10),
    (280, .948,   2, 11),
    (450, .949,   7, 12),
    (710, .940,  15, 17),
    (900, .933,  20, 26),
)


def is_hangul(cp):
    return 0xAC00 <= cp <= 0xD7A3 or 0x3131 <= cp <= 0x3163 or cp == 0x321C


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


def topology(glyph, coords, first, end):
    """Count connected shapes and counters after resolving stroke overlaps."""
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
    install(font, name, glyph, fitted, [w for w, *_ in FIT])
