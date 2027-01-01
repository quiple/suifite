"""Adjust the Thin master along stroke normals, preserving the source point order."""

from math import hypot

from fontTools.misc.roundTools import otRound


def samples(points):
    """Position, unit normal and control weights on a TrueType quadratic spline."""
    n = len(points) - 2
    for i in range(1, n+1):
        a, b, c = points[i-1:i+2]
        # Adjacent off-curve controls have an implied midpoint between them.
        if i > 1:
            a = (a+b)*.5
        if i < n:
            c = (b+c)*.5
        for t in (.125, .375, .625, .875):
            s = 1-t
            tangent = (b-a)*s + (c-b)*t
            normal = 1j*tangent / abs(tangent)
            left = s*s*(.5 if i > 1 else 1)
            right = t*t*(.5 if i < n else 1)
            yield a*s*s + b*2*s*t + c*t*t, normal, i, (left, 1-left-right, right)


def dot(p, q):
    return (p*q.conjugate()).real


def fit(outside, inside, ring=False):
    """Adjust the inner spline to follow the outside, even with fewer controls."""
    target = []
    for p, normal, *_ in samples(outside):
        if dot(inside[len(inside)//2]-p, normal) < 0:
            normal = -normal
        target.append((p, normal))

    # Distribute normal errors back to the controls. Three short iterations
    # allow the samples to slide around the bend. Keep both endpoints fixed.
    n = len(inside)-2
    for _ in range(3):
        step = [0j]*len(inside)
        total = [0.0]*len(inside)
        for x, _, i, weights in samples(inside):
            p, normal = min(target, key=lambda s: abs(s[0]-x))
            aim = hypot((33 if ring else 32)*normal.real, 30*normal.imag)
            correction = (aim-dot(x-p, normal))*normal
            for j, w in enumerate(weights, i-1):
                step[j] += w*correction
                total[j] += w
        for k in range(1, n+1):
            move = step[k]/total[k]
            if k == 1:  # Vertical tangent at the shoulder or side of a ring.
                move = complex(0, move.imag)
            if ring and k == n:
                move = complex(move.real, 0)
            inside[k] += move*1.25
    return inside


def quarters(flags):
    on = [k for k, b in enumerate(flags) if b == '1']
    assert len(on) == 4
    for a, b in zip(on, on[1:]+[on[0]+len(flags)]):
        yield [i % len(flags) for i in range(a, b+1)]


def fit_ring(outer, inner):
    """Keep the outside of ㅇ/ㅎ and match the sides and tops of Outfit O/o/0."""
    outer_flags, points, _ = outer
    flags, counter, _ = inner
    original = counter.copy()
    # Contours can start at different extrema and have opposite winding.
    arcs = [order for arc in quarters(flags) for order in (arc, arc[::-1])]
    for indices in quarters(outer_flags):
        if abs(points[indices[0]].real - points[indices[1]].real) > 2:
            indices.reverse()
        a = [points[i] for i in indices]
        arc = min(arcs, key=lambda s: abs(original[s[0]]-a[0])+abs(original[s[-1]]-a[-1]))
        b = [original[i] for i in arc]
        b[0] = a[0] + (33 if a[-1].real > a[0].real else -33)
        b[-1] = a[-1] + (30j if a[0].imag > a[-1].imag else -30j)
        b[1] = complex(b[0].real, b[1].imag)
        b[-2] = complex(b[-2].real, b[-1].imag)
        for i, p in zip(arc, fit(a, b, ring=True)):
            counter[i] = p


def arms(flags, p, branch):
    """Index each curve from its upright to its cut, outside edge first."""
    n = len(p)
    if branch:
        # One ㅅ arm per contour, or both in one 24-point contour.
        yield list(range(n-5, n)), list(range(4, -1, -1))
        if n == 24:
            yield list(range(7, 12)), list(range(16, 11, -1))
        return
    # The shoulder of ㄱ/ㄲ/ㅋ has a vertical tangent below the top bar.
    start = next(i for i in range(n) if flags[i] == '1' and flags[(i+1) % n] == '0'
                 and p[i].real == p[i-1].real and p[i].imag < p[i-1].imag)
    end = min(range(start, start+n-3), key=lambda i: p[i % n].imag)
    yield [i % n for i in range(start, end+1)], [i % n for i in range(start+n-3, end, -1)]


def fit_arm(flags, p, branch):
    for outside, inside in arms(flags, p, branch):
        if branch:
            if p[outside[-1]].imag > p[inside[-1]].imag:
                outside, inside = inside, outside
            # The two halves of a fork share the same upright and axis.
            center = (p[outside[0]].real+p[inside[0]].real)*.5
            for i in range(4, len(p)-4):
                if len(p) == 24 and i % 12 not in (4, 5, 6, 7):
                    continue
                p[i] = complex(center+(16 if p[i].real > center else -16), p[i].imag)
        else:
            for i in (inside[0], (inside[0]+1) % len(p)):
                p[i] = complex(p[outside[0]].real-32, p[i].imag)
        for edge in (outside, inside):
            p[edge[1]] = complex(p[edge[0]].real, p[edge[1]].imag)
        a = [p[i] for i in outside]
        b = [p[i] for i in inside]
        # Change the length of the cut along its original angle, pinning
        # the lower tip to preserve the baseline of the final consonant.
        tangent = a[-1]-a[-2]
        normal = 1j*tangent/abs(tangent)
        cut = b[-1]-a[-1]
        goal = hypot(32*normal.real, 30*normal.imag)
        b[-1] = a[-1] + cut*goal/abs(dot(cut, normal))
        # Some ㄲ arms end with a short straight segment.
        extra = flags[inside[-2]] == '1'
        if extra:
            b[-2] += b[-1]-p[inside[-1]]
        for i, z in zip(inside, fit(a, b[:-1] if extra else b)):
            p[i] = z
        p[inside[-1]] = b[-1]


def fit_curves(glyph, points, first, stop, branches):
    """Fit one jamo at a time. Complex coordinates make 1j a 90° rotation."""
    def write(start, pts):
        points[start:start+len(pts)] = [(otRound(z.real), otRound(z.imag)) for z in pts]

    circles = []
    for i in range(first, stop):
        start = glyph.endPtsOfContours[i-1]+1 if i else 0
        end = glyph.endPtsOfContours[i]+1
        flags = ''.join(str(t & 1) for t in glyph.flags[start:end])
        if '0' not in flags:
            continue
        pts = [complex(x, y) for x, y in points[start:end]]
        if flags.startswith('0'):
            circles.append((flags, pts, start))
        elif flags != '10010011001001':  # Leave the parentheses of ㈜ alone.
            fit_arm(flags, pts, flags in branches)
            write(start, pts)
    if circles:
        inner, outer = sorted(circles, key=lambda part: max(z.real for z in part[1]))
        fit_ring(outer, inner)
        write(inner[2], inner[1])
