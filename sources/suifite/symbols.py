"""Build mixed unit signs and numeric alternates with Schiavi's outlines."""

from copy import deepcopy
from math import acos, cos, hypot, pi, sin

from fontTools.misc.bezierTools import splitQuadraticAtT
from fontTools.misc.roundTools import otRound
from fontTools.pens.ttGlyphPen import TTGlyphPen
from fontTools.ttLib.tables._g_l_y_f import GlyphCoordinates

from hangul import FIT, inset, install, masters, place, round_shape

OUTFIT = (100, 500, 900)
WON = ("uni20A9", "uniFFE6")
CURRENCIES = ("dollar", "cent", *WON)
HEAVY = ".BRACKET.varAlt01"
NOTES = ("uni2669", "musicalnote", "uni266B", "uni266C")

# Keep the scale and baseline of SUITE signs independent of Hangul.
SIGN_FIT = ((.936, -5), (.939, -5), (.942, -3), (.949, -1), (.963, 2), (.975, 3))


def thin_sign(glyph, name, points):
    if name.endswith(".ss18") or name in {"arrowboth", "arrowupdn", "uni2015",
                                          "uni3008", "uni3009", "uni300A", "uni300B",
                                          "uni300C", "uni300D", "uni3014", "uni3015"}:
        # The acute joins in an arrow need a longer miter than Hangul.
        result = []
        start = 0
        for end in glyph.endPtsOfContours:
            p = points[start:end+1]
            result.extend(inset(p, "1"*len(p), 12.5, 12.5, miter_floor=.18))
            start = end+1
        return result
    return points


def black_sign(glyph, name, points):
    """Expand each stroke on both sides from the 710 master, in source units."""
    def offset(contour, index):
        # A positive gain adds ink. SUITE's outer contours normally run
        # clockwise, with the opposite winding on the holes.
        gain = 12
        if name in {"circle", "uni25CE", "uni25CF", "uni25D0", "uni25D1"}:
            radius = 8 if index >= 2 else 11
            if len(contour) == 9:
                # The flat edge of a half-disc stays exactly on the diameter.
                cx, cy = contour[0][0], contour[4][1]
                factor = 1-radius/abs(contour[4][0]-cx)
                return [(cx+factor*(x-cx), cy+factor*(y-cy)) for x, y in contour]
            return round_shape(contour, -radius, -radius)
        elif name == "uni2219" or (name == "uni203B" and index >= 2):
            return round_shape(contour, -12, -12)
        elif name in {"uni300E", "uni300F"}:
            # The white keyline in the double corner bracket is only 13 units.
            gain = 10 if index == 0 else 0
        elif name in {"uni261C", "uni261D", "uni261E", "uni261F"}:
            gain = 4  # preserve the slots between fingers
        elif name == "uni260E":
            gain = -15  # solid telephone has counterclockwise winding
        elif name == "uni260F":
            gain = 14 if index == 0 else 0
        elif name in {"uni2605", "uni2606", "uni2661", "heart"}:
            gain = 8
        elif name in {"triagup", "triagdn", "uni25B3", "uni25B6", "uni25B7",
                      "uni25BD", "uni25C0", "uni25C1"}:
            gain = 9
        elif name == "uni2015":
            gain = 9
        expanded = inset(contour, "", -gain, -gain, miter_floor=.45)
        if name == "arrowboth":
            # Keep the sharp tips at their original sidebearings.
            return [(x if i in (0, 7) else u, v)
                    for i, ((x, y), (u, v)) in enumerate(zip(contour, expanded))]
        return expanded

    result = []
    start = 0
    for i, end in enumerate(glyph.endPtsOfContours):
        result.extend(offset(points[start:end+1], i))
        start = end+1
    return result


def symbol(font, suite, name):
    """Fit a SUITE sign with separate Thin and Black outlines."""
    if name in NOTES:
        note(font, suite, name)
        return
    operators = {"circleplus": "plus", "uni2296": "minus", "circlemultiply": "multiply"}
    if name in operators:
        # Build in Unicode order alongside the other mathematical symbols.
        build_sign(font, name, lambda pen, get, put, scale: circled(get, put, operators[name], scale),
                   (.91, .856, .795))
        return
    source = masters(suite, name)
    if len(source) == 1:  # non-varying black telephone
        source *= 4
    if name == "uni261D":
        # The outer palm stops seven units short of the little finger at
        # Light. Extend its flat end just inside the finger's vertical.
        light = source[0][0]
        for i in (31, 32):
            light[i] = (light[i][0], light[100][1]+3)
    thin = thin_sign(suite["glyf"][name], name, source[0][0])
    black = black_sign(suite["glyf"][name], name, source[-1][0])
    layers = [(thin, source[0][1]), *source, (black, source[-1][1])]
    fitted = [place(p, width, scale, rise, 0)
              for (p, width), (scale, rise) in zip(layers, SIGN_FIT, strict=True)]
    install(font, name, suite["glyf"][name], fitted, [w for w, *_ in FIT])


def line(pen, points):
    pen.moveTo(points[0])
    for point in points[1:]:
        pen.lineTo(point)
    pen.closePath()


def note(font, suite, name):
    """Keep SUITE's tilted, open noteheads and the original advances."""
    pair = name in NOTES[2:]
    source = "uni266C" if pair else name
    widths = [width for _, width in masters(suite, source)]
    widths = [widths[0], *widths, widths[-1]]
    layers = []
    for (weight, *_), (scale, _), width in zip(FIT, SIGN_FIT, widths, strict=True):
        advance = otRound(width*scale)
        h = font.getGlyphSet(location={"wght": weight})["H"]
        pen = TTGlyphPen(None)
        h.draw(pen)
        points = pen.glyph().coordinates
        cap = points[0][1]
        upright = points[0][0]-points[1][0]
        # Allow the stem a little optical relief where it joins the head.
        stem = otRound(3+.88*upright)
        rx = otRound(141+.29*upright)
        ry = otRound(.91*rx)
        side = otRound(.88*stem+3)
        base = -19-.09*upright
        pen = TTGlyphPen(None)

        def head(cx, cy, top, slope=0):
            # An ellipse with a slight tilt. Split at its extrema so the
            # TrueType and cubic bounds agree, including on the inner oval.
            def oval(a, b, join):
                tilt = .11

                def point(t, gain=1):
                    return cx+gain*a*cos(t), cy+gain*b*sin(t+tilt)

                pen.moveTo(point(0))
                if join:
                    end = acos(1-stem/a)-2*pi
                    arcs = [(-pi/2-tilt, 2), (-pi, 2), (end, 3)]
                else:
                    arcs = [(pi/2-tilt, 2), (pi, 2), (3*pi/2-tilt, 2), (2*pi, 2)]
                start = 0
                for end, count in arcs:
                    step = (end-start)/count
                    for i in range(count):
                        control = point(start+(i+.5)*step, 1/cos(step/2))
                        t = end if i == count-1 else start+(i+1)*step
                        pen.qCurveTo(control, point(0 if t == 2*pi else t))
                    start = end
                if join:
                    pen.lineTo((cx+a-stem, top-slope*stem))
                    pen.lineTo((cx+a, top))
                pen.closePath()

            oval(rx, ry, True)
            oval(rx-side, ry-otRound(.91*side), False)

        if pair:
            bearing = min((advance-4*rx-56)/2, 84-.19*upright)
            span = advance-2*bearing-2*rx
            slope = .25
            top = cap+98
            head(bearing+rx, base+ry, top-slope*span, slope)
            head(advance-bearing-rx, base+ry+72, top, slope)
            thick = otRound((.91 if name == "uni266B" else .74)*stem)
            for i in range(1 if name == "uni266B" else 2):
                y = top-i*(thick+max(54, 95-.21*upright))
                left, right = bearing+2*rx, advance-bearing
                line(pen, [(left, y-slope*span), (right, y),
                           (right, y-thick), (left, y-thick-slope*span)])
        else:
            flag = name == "musicalnote"
            run = 228+.12*upright if flag else 0
            x, top = (advance-run)/2+rx, cap+12
            head(x-rx, base+ry, top)
            if flag:
                end = top-330-.22*upright
                # At the inflection, measure thickness normal to the tangent.
                # A horizontal offset alone leaves a pinch in the flag.
                slope = .48*(top-end)/run
                dy = .47*stem/hypot(1, slope)
                for sign in (1, -1):
                    start = x if sign == 1 else x+run-stem
                    finish = start+sign*run
                    u = x+(run-stem)/2+sign*dy*slope
                    v = (top+end)/2+sign*dy
                    if sign == 1:
                        pen.moveTo((start, top))
                    else:
                        pen.lineTo((start, end))
                    pen.qCurveTo((start, v+slope*(u-start)), (u, v))
                    pen.qCurveTo((finish, v+slope*(u-finish)), (finish, end if sign == 1 else top))
                pen.closePath()
        glyph = pen.glyph()
        layers.append((list(glyph.coordinates), advance))
    install(font, name, glyph, layers, [w for w, *_ in FIT])


def won(font):
    """Draw both widths from the fork's W, H crossbar and dollar stroke."""
    letters, bars, dollars = (masters(font, key) for key in ("W", "H", "dollar"))
    for name in WON:
        for split in (False, True):
            layers = []
            for i, (points, advance) in enumerate(letters):
                assert len(points) == 13
                # Narrow the distances between the four diagonal axes. Give
                # the stems more room than a simple horizontal squeeze would.
                stem = points[9][0] - points[10][0]
                gain = stem * (.18, .14, .10)[i] / 2
                edges = (0, -1, 1, 1, -1, 0, 1, -1, 0, 1, -1, -1, 1)
                body = [(.80*(x-advance/2) + d*gain, y)
                        for (x, y), d in zip(points, edges, strict=True)]
                tip = (body[3][0]-body[10][0])/2 + (46, 50, 56)[i]
                width = (font["head"].unitsPerEm if name == "uniFFE6" else
                         2*otRound(tip + (53, 39, 27)[i]))
                h, dollar = bars[i][0], dollars[i][0]
                middle = (h[8][1]+h[10][1])/2
                half = (dollar[-4][0]-dollar[-3][0])/2
                low, high = middle-half, middle+half
                pen = TTGlyphPen(None)
                line(pen, [(width/2+x, y) for x, y in body])

                def bar(a, b):
                    line(pen, [(width/2+a, low), (width/2+b, low),
                               (width/2+b, high), (width/2+a, high)])

                if split:
                    # Anchor each stub midway into the slanted outer stem.
                    def edge(j, k):
                        x, a = body[j]
                        u, b = body[k]
                        return x+(u-x)*(middle-a)/(b-a)

                    left = edge(10, 11) + stem*.45
                    right = edge(3, 2) - stem*.45
                    bar(-tip, left)
                    bar(right, tip)
                else:
                    bar(-tip, tip)
                glyph = pen.glyph()
                layers.append((list(glyph.coordinates), width))
            install(font, name + (HEAVY if split else ""), glyph, layers, OUTFIT)


def build_sign(font, name, draw, *master_values):
    # Redraw from the Outfit masters, without expanding the IUP data on the
    # original glyphs. Track the point order across masters before encoding.
    layers = []
    for index, weight in enumerate(OUTFIT):
        pen = TTGlyphPen(None)

        def get(source, boost=None):
            outlines = masters(font, source)
            p, width = outlines[index]
            if not boost or weight == 900:
                return p, width
            # Sample further along the same Outfit axis for small figures.
            # Black always uses the original endpoint.
            q, other = outlines[index+1]
            t = boost[index]/(OUTFIT[index+1]-weight)
            return ([(x+t*(u-x), y+t*(v-y)) for (x, y), (u, v) in zip(p, q, strict=True)],
                    width+t*(other-width))

        def put(source, dx=0, dy=0, scale=1, first=0, end=None, boost=None, xscale=None):
            points, width = get(source, boost)
            part = deepcopy(font["glyf"][source])
            ends = part.endPtsOfContours[first:end]
            start = part.endPtsOfContours[first-1]+1 if first else 0
            stop = ends[-1]+1
            part.endPtsOfContours = [k-start for k in ends]
            part.numberOfContours = len(ends)
            part.flags = part.flags[start:stop]
            part.coordinates = GlyphCoordinates(((xscale or scale)*x+dx, scale*y+dy)
                                                for x, y in points[start:stop])
            part.draw(pen, None)
            return width*scale

        width = draw(pen, get, put, *(values[index] for values in master_values))
        glyph = pen.glyph()
        signature = (glyph.flags, glyph.endPtsOfContours)
        if layers:
            assert signature == previous, (name, weight)
        previous = signature
        layers.append((list(glyph.coordinates), otRound(width)))
    install(font, name, glyph, layers, OUTFIT)


def zero(pen, get, put):
    width = put("zero")
    points, _ = get("zero")
    outer = points[:16]
    hole = points[16:]
    x, y = zip(*hole)
    cx, cy = (min(x)+max(x))/2, (min(y)+max(y))/2
    stem = min(x) - min(a for a, b in outer)
    # Both ends of the diagonal are buried in the ring, even at Thin.
    a, b = .52*(cx-min(x)) + .19*stem, .855*(cy-min(y)) + .32*stem
    thickness = min(.42*stem, .24*(cx-min(x)))
    u, v = b*thickness/hypot(a, b), -a*thickness/hypot(a, b)
    line(pen, [(cx+s*a+t*u, cy+s*b+t*v) for s, t in
               ((-1, 1), (1, 1), (1, -1), (-1, -1))])
    return width


def one(pen, get, put):
    # SUITE ss17 combines a slanted flag and a foot.
    points, _ = get("one.ss01")
    width = get("one.tf")[1]
    put("one.ss01", width*.55-(points[3][0]+points[4][0])/2)
    put("one.tf", first=2)
    return width


DIGITS = ("zero", "one", "two", "three", "four", "five",
          "six", "seven", "eight", "nine")

# Minimum space between figures and optical shift of the pair, in OUTFIT
# master order. At Black the flag of the 1 in ⑩ needs extra room on the left.
PAIR_FIT = {
    10: ((50, 52, 46), (1, 1, 12)),
    11: ((68, 68, 64), (0, 0, 0)),
    12: ((54, 54, 46), (0, 0, 0)),
    13: ((50, 50, 46), (0, 0, 2)),
    14: ((50, 50, 46), (0, 0, 5)),
    15: ((54, 54, 48), (0, 0, 4)),
}


def enclosure(get, put):
    """Match the two contours of Outfit's copyright sign to the enclosed type."""
    h, _ = get("H")
    cap = h[0][1]
    points, _ = get("copyright")
    outer, inner = points[:20], points[50:]
    assert len(inner) == 16

    def ring(p, contour, height):
        x, y = zip(*p)
        scale = height/(max(y)-min(y))
        put("copyright", 500-scale*(min(x)+max(x))/2, (cap-scale*(min(y)+max(y)))/2,
            scale, first=contour, end=contour+1)

    diameter = cap+178
    # Match the *scaled* digit stems. The copyright outline adds 2–4
    # units at the sides compared with its horizontal stroke.
    thickness = 3+.57*(h[0][0]-h[1][0])
    ring(outer, 0, diameter)
    ring(inner, 2, diameter-2*thickness)
    return cap


def circled_number(get, put, number, gap=0, shift=0):
    cap = enclosure(get, put)
    pair = number >= 10
    boost = (100, 156) if pair else (54, 27)
    height = get("H", boost)[0][0][1]
    scale = (.48 if pair else .61)*cap/height
    # Preserve the common baseline and round overshoots at each size.
    parts = []
    for char in str(number):
        key = DIGITS[int(char)]
        points, _ = get(key, boost)
        xs = [x for x, y in points]
        parts.append((key, min(xs), max(xs)))
    x = 500+shift - (sum(right-left for _, left, right in parts)*scale + gap)/2
    if number == 1:
        stem = [x for x, y in get("one", boost)[0][:4]]
        x -= .7*scale*(min(stem)-parts[0][1])/2
    for key, left, right in parts:
        put(key, x-scale*left, (cap-height*scale)/2, scale, boost=boost)
        x += scale*(right-left)+gap
    return 1000


def circled(get, put, letter, scale=None):
    # Reuse both contours of ①, also after the source © has been replaced.
    put("uni2460", end=2)
    cap = get("H")[0][0][1]
    # Operators share a scale so the minus matches the bar of the plus.
    boost = None
    if scale is None:
        boost = (54, 27) if letter in {"N", "C"} else (30, 15)
    x, y = zip(*get(letter, boost)[0])
    if scale is None:
        scale = cap*{"N": .61, "C": .64}.get(letter, .72)/(max(y)-min(y))
    dx = 500-scale*(max(x)+min(x))/2 - (12 if letter == "C" else 0)
    dy = (cap-scale*(max(y)+min(y)))/2
    put(letter, dx, dy, scale, boost=boost)
    return 1000


def warning(pen, get, put, fit):
    """Round the three tips and keep the inner edges parallel to the frame."""
    half, bottom, top, corner, stroke, height, padding = fit

    def triangle(radius, base, apex, trim, reverse=False):
        vertices = [(500, apex), (500-radius, base), (500+radius, base)]
        if reverse:
            vertices.reverse()
        for i, (x, y) in enumerate(vertices):
            def toward(neighbor):
                u, v = neighbor
                t = trim/hypot(u-x, v-y)
                return x+t*(u-x), y+t*(v-y)

            start = toward(vertices[i-1])
            if i:
                pen.lineTo(start)
            else:
                pen.moveTo(start)
            # Include the extrema so TrueType and CFF agree on the bounds.
            end = toward(vertices[(i+1) % 3])
            a, b = abs(x-start[0]), abs(x-end[0])
            t = .5 if x == 500 else a/(a+b)
            for _, control, point in splitQuadraticAtT(start, (x, y), end, t):
                pen.qCurveTo(control, point)
        pen.closePath()

    triangle(half, bottom, top, corner)
    slope = (top-bottom)/half
    apex = top-stroke*hypot(1, slope)
    base = bottom+stroke
    triangle((apex-base)/slope, base, apex, 12, reverse=True)
    xx, yy = zip(*get("exclam")[0])
    scale = height/(max(yy)-min(yy))
    put("exclam", 500-scale*(min(xx)+max(xx))/2, base+padding-scale*min(yy), scale)
    return 1000


def registered(pen, get, put):
    """Keep ® raised and smaller than the full-size enclosed characters."""
    points, _ = get("registered")
    h = get("H")[0]
    stem = h[0][0]-h[1][0]
    outer, inner = points[:16], points[24:40]
    diameter, thickness = 401+.66*stem, 13+.28*stem
    width = diameter+2*(87-.19*stem)
    center = max(y for x, y in outer)-diameter/2
    for contour, index, size in ((outer, 0, diameter), (inner, 3, diameter-2*thickness)):
        xx, yy = zip(*contour)
        scale = size/(max(yy)-min(yy))
        put("registered", (width-scale*(min(xx)+max(xx)))/2,
            center-scale*(min(yy)+max(yy))/2, scale, first=index, end=index+1)
    boost = (180, 158)
    xx, yy = zip(*get("R", boost)[0])
    scale = (222+.10*stem)/(max(yy)-min(yy))
    put("R", (width-scale*(min(xx)+max(xx)))/2+1,
        center-scale*(min(yy)+max(yy))/2, scale, boost=boost)
    return width


def wordmark(get, put, initial):
    """Fit the same optically weighted capital M to both superscript pairs."""
    h = get("H")[0]
    cap, stem = h[0][1], h[0][0]-h[1][0]
    boost = (92, 234)
    height = get("H", boost)[0][0][1]
    # The top aligns with the capitals. Leave Outfit's overshoot on the S.
    scale = (cap-319)/height
    # At Black use a little extra width to keep the sides of the M clear.
    xscale = scale * (1 + .08*max(0, (stem-115)/85))
    bearing = otRound(60-.13*stem)
    gap = otRound(69-.09*stem)
    x = bearing
    for letter in (initial, "M"):
        xs = [a for a, b in get(letter, boost)[0]]
        left, right = min(xs), max(xs)
        put(letter, x-left*xscale, 319, scale, boost=boost, xscale=xscale)
        x += (right-left)*xscale + gap
    return x-gap+bearing


def space_fractions(font):
    # Keep Outfit's split fraction bars and numbers intact. The diagonals
    # approach the 3 and the 4 much faster than they approach the narrow 1.
    # Keep the same advance increment for all three vulgar fractions.
    for name, cut, shifts in (
        ("onehalf", 4, (0, 8, 10)),
        ("onequarter", 4, (0, 0, 5)),
        ("threequarters", 5, (0, 7, 24)),
        ("percent", 3, (0, 0, 22)),
    ):
        glyph = font["glyf"][name]
        first = glyph.endPtsOfContours[0 if name == "percent" else 1]+1
        last = glyph.endPtsOfContours[cut-1]+1
        layers = []
        for i, (points, advance) in enumerate(masters(font, name)):
            shift = shifts[i]
            padding = shift if name == "percent" else (0, 8, 24)[i]
            if name == "percent":
                shift = -shift  # lower right circle comes first
            moved = [(otRound(x)+padding+d, otRound(y))
                     for part, d in ((points[:first], 0), (points[first:last], -shift),
                                     (points[last:], shift))
                     for x, y in part]
            layers.append((moved, advance+2*padding))
        install(font, name, glyph, layers, OUTFIT)


def add_signs(font, suite):
    won(font)

    def sign(name, draw, *master_values):
        build_sign(font, name, draw, *master_values)

    def subscript(pen, get, put):
        y = min(b for a, b in get(sup)[0])
        return put(sup, dy=-125-y)

    def punctuation(pen, get, put):
        width = get("one.tf")[1]/2
        put(mark, (width-get(mark)[1])/2)
        return width

    def two_dots(pen, get, put):
        # Keep left and right dot identities stable throughout interpolation.
        points, width = get("period")
        y = [b for a, b in points]
        shift = (get("H")[0][0][1]-min(y)-max(y))/2
        put("period", dy=shift)
        put("period", width+36, shift)
        return 2*width+36

    def unit(pen, get, put):
        width = put("m")
        top = max(y for x, y in get("m")[0])
        bottom = min(y for x, y in get(power)[0])
        return width-24 + put(power, width-24, top-bottom-26)

    def temperature(pen, get, put):
        top = max(y for x, y in get("degree")[0])
        width = put("degree", dy=.13*top, scale=.87)
        return width + put(letter, width)

    for i, sup in enumerate(("uni00B9", "uni00B2", "uni00B3", "uni2074"), 1):
        sign(f"uni208{i}", subscript)
    for mark in ("period", "comma"):
        sign(mark+".tf", punctuation)
    for name, power in (("uni33A1", "uni00B2"), ("uni33A5", "uni00B3")):
        sign(name, unit)
    for name, letter in (("uni2103", "C"), ("uni2109", "F")):
        sign(name, temperature)
    sign("uni00AD", lambda pen, get, put: put("hyphen"))
    sign("twodotenleader", two_dots)
    for number in range(1, 16):
        sign(f"uni{0x245F+number:04X}",
             lambda pen, get, put, *fit: circled_number(get, put, number, *fit),
             *PAIR_FIT.get(number, ()))
    sign("uni24C3", lambda pen, get, put: circled(get, put, "N"))
    sign("uni24D8", lambda pen, get, put: circled(get, put, "i"))
    sign("uni26A0", warning, ((480, -63, 795, 42, 24, 490, 80),
                             (500, -71, 820, 70, 65, 430, 68),
                             (510, -76, 854, 100, 98, 372, 54)))
    # Reserve the original glyph ID. Fill ㉼ after importing 참 and 고.
    sign("uni327C", lambda pen, get, put: put("uni2460", end=2))
    sign("copyright", lambda pen, get, put: circled(get, put, "C"))
    sign("registered", registered)
    sign("zero.ss17", zero)
    sign("one.ss17", one)
    for direction in ("left", "right", "up", "down"):
        symbol(font, suite, "arrow"+direction+".ss18")

    for name, initial in (("uni2120", "S"), ("trademark", "T")):
        sign(name, lambda pen, get, put: wordmark(get, put, initial))
    space_fractions(font)
