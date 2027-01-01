"""Fit joined strokes within each jamo without bridging separate letters."""

from itertools import combinations


def move(points, edge, axis, value):
    for i in edge:
        x, y = points[i]
        points[i] = (x, value) if axis else (value, y)


def limits(p, indices, axis):
    values = [p[i][axis] for i in indices]
    return min(values), max(values)


def segments(g, contours, light):
    """Straight contour edges, with their outward normals in SUITE Light."""
    for part in contours:
        for i in part:
            j = i-1 if i > part.start else part.stop-1
            if not g.flags[i] & g.flags[j] & 1:
                continue
            for axis in (0, 1):
                if light[i][axis] != light[j][axis]:
                    continue
                a, b = light[j][1-axis], light[i][1-axis]
                if abs(b-a) > 3:
                    sign = (1 if b > a else -1) * (1 if axis else -1)
                    yield part, (j, i), axis, sign


def overlap(p, first, second, axis):
    a, b = limits(p, first, axis)
    c, d = limits(p, second, axis)
    return min(b, d) - max(a, c)


def corners(edges, refs):
    """Edges of overlapping strokes forming one outside line in all four masters."""
    for (a, u, axis, sign), (b, v, other, direction) in combinations(edges, 2):
        if a == b or axis != other or sign != direction:
            continue
        if abs(refs[0][u[0]][axis] - refs[0][v[0]][axis]) > 1:
            continue
        if axis == 0 and (len(a) == 4) != (len(b) == 4):
            # A curved shoulder meets the end of a horizontal bar. A
            # vertical tick above it (ㅊ) has its own optical alignment.
            bar = a if len(a) == 4 else b
            l, r = limits(refs[0], bar, 0)
            bottom, top = limits(refs[0], bar, 1)
            if top-bottom > r-l:
                continue
        if all(max(p[i][axis] for i in u+v) - min(p[i][axis] for i in u+v) <= 1
               and overlap(p, u, v, 1-axis) > 0 for p in refs):
            yield a, u, b, v, axis


def neighboring(part, index, step):
    return part[(index - part.start + step) % len(part)]


def fit_corner(g, refs, p, a, u, b, v, axis, thin=False):
    light = refs[0]
    if len({p[i][axis] for i in u+v}) == 1:
        return
    curved_a = any(not g.flags[i] & 1 for i in a)
    curved_b = any(not g.flags[i] & 1 for i in b)
    if not curved_a and not curved_b:
        # Align the short end of the bar to the long side of the stem.
        def length(edge):
            return abs(light[edge[0]][1-axis] - light[edge[1]][1-axis])
        if length(u) < length(v):
            u, v = v, u
        move(p, v, axis, p[u[0]][axis])
    elif axis == 0 and curved_a and curved_b:
        # A pair of ㅅ arms shares one vertical all the way to the fork.
        right = light[u[0]][1] > light[u[1]][1]
        walls = [i for part in (a, b) for i in part
                 if all(q[i][0] == q[u[0]][0] for q in refs)]
        xs = [p[i][0] for i in walls]
        target = round((min(xs) + max(xs))/2) if thin else (min if right else max)(xs)
        move(p, walls, 0, target)
    elif axis == 0:
        if curved_b:
            a, u, b, v = b, v, a, u
        # The right shoulder of a curved ㄱ abuts a horizontal bar. Move
        # both sides together with their tangent controls to preserve
        # stroke weight and the space between the two arms of ㄲ.
        top, foot = u
        if light[top][1] <= light[foot][1] or len(b) != 4:
            return
        outer = neighboring(a, foot, 1)
        inner = [neighboring(a, top, step) for step in (-1, -2, -3)]
        if light[inner[0]][1] != light[top][1] or light[inner[1]][1] != light[foot][1]:
            return
        target = min(p[v[0]][0], p[foot][0], p[outer][0])
        width = p[foot][0] - p[inner[1]][0]
        move(p, (top, foot, outer, *v), 0, target)
        move(p, inner, 0, target - width)


def caps(contours, edges, light):
    """Recognize narrow stroke ends meeting the middle of a crossing bar."""
    # In the 1000 UPM Light reference, uprights are at most 72 units
    # wide. Allow for rounding and short caps that stop just shy of a bar.
    for bar in contours:
        if len(bar) != 4:
            continue
        for axis in (0, 1):
            lo, hi = limits(light, bar, axis)
            l, r = limits(light, bar, 1-axis)
            if hi-lo > 77 or r-l < 82:
                continue
            for part, tip, normal, sign in edges:
                if part == bar or normal != axis:
                    continue
                x = light[tip[0]][axis]
                if not lo-14 <= x <= hi+14:
                    continue
                a, b = limits(light, tip, 1-axis)
                if b-a < 13 or b-a > 80 or min(b, r)-max(a, l) < .55*(b-a):
                    continue
                yield tip, bar, axis, sign


def join_groups(g, cuts, light):
    contours = [range(a+1, b+1) for a, b in zip([-1]+list(g.endPtsOfContours), g.endPtsOfContours)]
    for first, stop in zip(cuts, cuts[1:]):
        parts = contours[first:stop]
        if len(parts) >= 2:
            yield parts, list(segments(g, parts, light))


def fit_caps(p, contacts):
    # Keep the cap inside its bar. Rounding must leave real overlap even
    # when the source strokes met at a single coordinate.
    for tip, bar, axis, sign in contacts:
        lo, hi = limits(p, bar, axis)
        if sign < 0:
            lo, hi = -hi, -lo
        x = sign*p[tip[0]][axis]
        if x < lo + 2 or x > hi:
            move(p, tip, axis, sign * min(hi, max(x, lo + 5)))


def fit_joins(g, cuts, masters, thin=None, black=None):
    """Recognize contacts in the fitted SUITE masters, then fit all weights."""
    refs = [p.copy() for p, _ in masters]
    layers = [p for p, _ in masters] + [p for p in (thin, black) if p is not None]
    for parts, edges in join_groups(g, cuts, refs[0]):
        for corner in corners(edges, refs):
            for p in layers:
                fit_corner(g, refs, p, *corner, thin=p is thin)
        contacts = list(caps(parts, edges, refs[0]))
        for p in layers:
            fit_caps(p, contacts)
