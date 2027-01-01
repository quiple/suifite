"""Regression checks for the variable Suifite fonts. Run after build.py."""

from copy import deepcopy
from math import hypot, sqrt
from statistics import mean, median

import pathops
import uharfbuzz as hb
from fontTools.ttLib import TTFont
from fontTools.ttLib.tables._g_l_y_f import GlyphCoordinates
from fontTools.varLib.instancer import normalize
from fontTools.varLib.models import supportScalar

from paths import TTF, WOFF, FORK, RELEASE, HANGUL_SOURCE, SOURCES
from enclosed import ITALICS, JAMO, KOREAN, LETTERS, NEGATIVES, PHONOGRAM, SYLLABLE_X
from curves import arms, quarters, samples
from hangul import (BRANCH, FIT, arm_limits, boundaries, hangul_advance, horizontal_bars, is_hangul,
                    jamo, masters, medial_arms, outline, place, rieul_edges, straight_stems,
                    topology, uprights)
from joins import caps, corners, fit_joins, join_groups, limits
from symbols import HEAVY, WON

WEIGHTS = tuple(range(100, 901, 100))
DESIGN_WEIGHTS = tuple(row[0] for row in FIT)
KNOTS = tuple(sorted(set(WEIGHTS + DESIGN_WEIGHTS)))
STYLES = ("Thin", "ExtraLight", "Light", "Regular", "Medium", "SemiBold", "Bold", "ExtraBold", "Black")
HANGUL = range(0xAC00, 0xD7A4)
# Count the bars independently of the edge matcher. The two halves of ㅃ
# share both horizontal strokes in this design.
BAR_COUNTS = {letter: count for count, group in enumerate((
    "-ㅅㅆㅇㅣ", "ㄱㄳㄴㅈㅊㅎㅏㅐㅓㅔㅗㅚㅛㅜㅟㅠㅡㅢ", "ㄲㄵㄶㄷㅁㅂㅃㅄㅉㅋㅍㅑㅒㅕㅖㅘㅙㅝㅞ㈜",
    "ㄹㄽㅌ", "ㄸㄺㅀ", "ㄻㄼㄿ", "ㄾ",
)) for letter in group}
ALPHABET = LETTERS | ITALICS | {PHONOGRAM: "P"}
CIRCLED = "①②③④⑤⑥⑦⑧⑨⑩⑪⑫⑬⑭⑮©⊕⊖⊗" + "".join(map(chr, ALPHABET | KOREAN))
REVERSED = "".join(map(chr, NEGATIVES))
NOTES = "♩♪♫♬"
MARKS = {
    "trademark": (2, 0), "uni2120": (2, 0),
    "registered": (2, 2), "copyright": (2, 1),
    "onehalf": (4, 0), "onequarter": (4, 0), "threequarters": (4, 0),
    "percent": (3, 2),
}


def shape(face, value, weight, features=None):
    face.set_variations({"wght": weight})
    buf = hb.Buffer()
    buf.add_str(value)
    buf.guess_segment_properties()
    hb.shape(face, buf, features)
    return [(g.codepoint, g.cluster, pos.x_advance, pos.x_offset, pos.y_offset)
            for g, pos in zip(buf.glyph_infos, buf.glyph_positions)]


def coordinates(font, name, weights):
    """Compare locations in user space even when the fonts have different defaults."""
    axis, = font["fvar"].axes
    bounds = (axis.minValue, axis.defaultValue, axis.maxValue)
    base, controls = font["glyf"]._getCoordinatesAndControls(name, font["hmtx"].metrics)
    deltas = []
    for var in font["gvar"].variations[name]:
        if None in var.coordinates:
            var = deepcopy(var)
            var.calcInferredDeltas(base, controls.endPts)
        deltas.append((var.axes, GlyphCoordinates(var.coordinates)))
    result = []
    for weight in weights:
        location = {"wght": normalize(weight, bounds)}
        coords = base.copy()
        for axes, delta in deltas:
            factor = supportScalar(location, axes)
            if factor:
                coords += delta * factor
        coords.toInt()
        result.append(coords)
    return controls, result


def layers_at(font, name, weights):
    _, points = coordinates(font, name, weights)
    return [(list(p[:-4]), p[-3][0] - p[-4][0]) for p in points]


def default_instance(font):
    axis, = font["fvar"].axes
    assert (axis.axisTag, axis.minValue, axis.defaultValue, axis.maxValue) == ("wght", 100, 400, 900)
    assert font["OS/2"].usWeightClass == 400
    names = font["name"]
    for lang, family in ((0x409, "Suifite"), (0x412, "스위핏")):
        for key, expected in ((1, family), (2, "Regular"), (4, family + " Regular"),
                              (16, family), (17, "Regular")):
            assert str(names.getName(key, 3, 1, lang)) == expected
    assert names.getDebugName(6) == "Suifite-Regular"
    labels = {v.Value: names.getDebugName(v.ValueNameID)
              for v in font["STAT"].table.AxisValueArray.AxisValue if v.AxisIndex == 0}
    for instance, w, style in zip(font["fvar"].instances, WEIGHTS, STYLES, strict=True):
        assert instance.coordinates == {"wght": w}
        assert names.getDebugName(instance.subfamilyNameID) == labels[w] == style
        assert names.getDebugName(instance.postscriptNameID) == "Suifite-" + style
    face = hb.Face(TTF.read_bytes())
    default, regular = hb.Font(face), hb.Font(face)
    regular.set_variations({"wght": 400})
    for gid in range(face.glyph_count):
        assert default.get_glyph_extents(gid) == regular.get_glyph_extents(gid), gid
        assert default.get_glyph_h_advance(gid) == regular.get_glyph_h_advance(gid), gid
    print("Default outlines and advances match Regular 400, all nine names verified")


def tables(font, fork, release, suite):
    web = TTFont(WOFF)
    cmap = font.getBestCmap()
    required = {*range(0x24B6, 0x24EA), 0x2117, 0x1F12B, 0x1F12C, *range(0x1F150, 0x1F16A)}
    assert len({cmap[cp] for cp in required}) == 81
    required.update(range(0x3260, 0x327F))
    required.update(map(ord, NOTES))
    assert len({cmap[cp] for cp in required}) == len(required)
    assert cmap.keys() == fork.getBestCmap().keys() | suite.getBestCmap().keys() | required
    bmp = {cp: name for cp, name in cmap.items() if cp <= 0xFFFF}
    for platform, encoding in ((0, 3), (3, 1), (0, 4), (3, 10)):
        table = font["cmap"].getcmap(platform, encoding)
        assert table.cmap == (bmp if table.format == 4 else cmap)
    for a, b in ("℗Ⓟ", "©Ⓒ"):
        first, second = cmap[ord(a)], cmap[ord(b)]
        assert first != second and coordinates(font, first, WEIGHTS) == coordinates(font, second, WEIGHTS)
    assert fork.getBestCmap().items() <= font.getBestCmap().items()
    assert not {"I.ss17", "l.ss17"}.intersection(font.getGlyphOrder())
    assert font.getGlyphOrder() == web.getGlyphOrder()
    for tag in ("cmap", "name", "OS/2", "GDEF", "GPOS", "GSUB", "hmtx", "gvar", "fvar", "STAT", "BASE"):
        assert font.getTableData(tag) == web.getTableData(tag), tag
    for n in font.getGlyphOrder():
        assert font["glyf"][n].compile(font["glyf"]) == web["glyf"][n].compile(web["glyf"]), n
    for n in fork.getGlyphOrder():
        assert font.getGlyphID(n) == fork.getGlyphID(n)
        if n in MARKS:
            continue  # optical adjustments checked separately below
        source, original = fork, n
        if n in ("cent.BRACKET.varAlt01", "dollar.BRACKET.varAlt01"):
            source, original = release, n.replace("varAlt01", "600")
        assert coordinates(font, n, WEIGHTS) == coordinates(source, original, WEIGHTS), n
    for tag in ("GSUB", "GPOS"):
        def tags(f):
            return {r.FeatureTag for r in f[tag].table.FeatureList.FeatureRecord}
        assert tags(fork) | tags(suite) <= tags(font)
    assert "quiple@quiple.dev" in font["name"].getDebugName(10)
    print("TTF / WOFF2 and unchanged Outfit glyphs verified")


def shaping(font):
    face = hb.Font(hb.Face(TTF.read_bytes()))
    fork = hb.Font(hb.Face(FORK.read_bytes()))
    original = hb.Font(hb.Face(RELEASE.read_bytes()))

    def names(text, w, feat=None):
        return [font.getGlyphName(g[0]) for g in shape(face, text, w, feat)]

    signs = CIRCLED + REVERSED + NOTES
    enclosed = [font.getBestCmap()[ord(c)] for c in signs]
    for w in sorted((*WEIGHTS, 599, 601, 735)):
        assert names(signs, w) == enclosed
        latin = "AV WAVE To ffi ffl fj ft outfit outfitter 2a 3o aegkmnt 0123456789 Éñ x\u0301\u0327"
        for tag in ("kern", "ccmp", "dlig", "frac", "liga", "ordn", "pnum", "salt",
                    "ss01", "sups", "tnum", "mark", "mkmk"):
            features = {tag: True}
            actual, expected = shape(face, latin, w, features), shape(fork, latin, w, features)
            # Between named weights, new integer peaks can round both the
            # advance and the pair adjustment by one unit each.
            for a, b in zip(actual, expected, strict=True):
                assert a[:2] == b[:2], (w, tag, a, b)
                assert max(abs(x-y) for x, y in zip(a[2:], b[2:])) <= (0 if w in WEIGHTS else 2), (w, tag, a, b)
        for fraction, char in (("1/2", "½"), ("1/4", "¼"), ("3/4", "¾")):
            assert shape(face, fraction, w, {"frac": True}) == shape(face, char, w)
        suffix = HEAVY if w >= 600 else ""
        assert names("$¢Đ", w) == ["dollar"+suffix, "cent"+suffix, "Dcroat"]
        assert names("한$¢글", w)[1:3] == names("$¢", w)
        if w >= 600:
            for a, b in zip(shape(face, "$¢", w), shape(original, "$¢", w), strict=True):
                assert abs(a[2]-b[2]) <= (0 if w in WEIGHTS else 1) and a[3:] == b[3:], (w, a, b)
        assert names("Il01", w, {"ss17": True}) == ["I", "l", "zero.ss17", "one.ss17"]
        assert names("₩￦", w) == [n+suffix for n in WON]
        assert names("₩", w, {"fwid": True}) == [WON[1]+suffix]
        assert names("금액₩￦", w, {"fwid": True})[-2:] == [WON[1]+suffix]*2
        assert names("↑→↓←", w, {"ss18": True}) == ["arrow"+d+".ss18" for d in ("up", "right", "down", "left")]
        assert names("1.,", w, {"tnum": True}) == ["one.tf", "period.tf", "comma.tf"]
        for tag in ("sinf", "subs"):
            assert names("1234", w, {tag: True}) == names("₁₂₃₄", w)
        glyphs = shape(face, "".join(map(chr, HANGUL)), w)
        assert [g[0] for g in glyphs] == [font.getGlyphID(font.getBestCmap()[cp]) for cp in HANGUL]
        assert len({g[2] for g in glyphs}) == 1
        for gid, *_ in glyphs:
            bounds = face.get_glyph_extents(gid)
            assert bounds and bounds.width > 0 > bounds.height
            assert bounds.y_bearing <= 1000 and bounds.y_bearing + bounds.height >= -260
    print("HarfBuzz shaping, 599/600, Latin layout and 11,172 syllables at 12 weights verified")


def won(font):
    face = hb.Font(hb.Face(TTF.read_bytes()))
    upm = font["head"].unitsPerEm
    for w in range(100, 901):
        narrow, full = shape(face, "₩￦", w)
        suffix = HEAVY if w >= 600 else ""
        assert [font.getGlyphName(g[0]) for g in (narrow, full)] == [n+suffix for n in WON]
        assert narrow[2] < full[2] == upm
        assert shape(face, "₩", w, {"fwid": True}) == [(full[0], 0, *full[2:])]
        for gid, _, width, *_ in (narrow, full):
            box = face.get_glyph_extents(gid)
            assert abs(2*box.x_bearing+box.width-width) <= 2
    for name in WON:
        base, split = (layers_at(font, n, WEIGHTS) for n in (name, name+HEAVY))
        for (p, width), (q, alt_width) in zip(base, split, strict=True):
            assert width == alt_width and p[:13] == q[:13]
            assert len(p) == 17 and len(q) == 21
            assert max(x for x, y in q[13:17]) < width/2 < min(x for x, y in q[17:])
            assert topology(font["glyf"][name+HEAVY], q, 0, 3) == (1, 0)
    print("Both won signs, fullwidth substitution and 600 boundary verified at 801 weights")


def marks(font, fork):
    for w in range(100, 901, 10):
        glyphs = font.getGlyphSet(location={"wght": w})
        originals = fork.getGlyphSet(location={"wght": w})

        def outline(source, name):
            path = pathops.Path()
            source[name].draw(path.getPen())
            return path

        def width(c):
            return c.bounds[2]-c.bounds[0]

        one = width(next(outline(glyphs, "uni00B9").contours))
        stems = []
        for name, expected in MARKS.items():
            path = outline(glyphs, name)
            parts = list(path.contours)
            if name in {"trademark", "uni2120"}:
                m = parts[-1]
                gap = m.bounds[0]-max(c.bounds[2] for c in parts[:-1])
                stem = m.points[0][0]-m.bounds[0]
                assert 50 <= gap <= 67 and .85*one <= stem <= 1.1*one, (name, w, gap, stem)
                assert min(path.bounds[0], glyphs[name].width-path.bounds[2]) >= 33
                if name == "trademark":
                    assert abs(width(parts[0])-stem) <= 2
                stems.append(stem)
            elif name in {"registered", "copyright"}:
                outer, inner = parts[:2]
                ring = (width(outer)-width(inner))/2
                if name == "registered":
                    assert 418 <= width(outer) <= 529 and outer.bounds[1] >= 189, w
                    stroke = width(parts[3])  # R upright
                else:
                    c = parts[2]
                    mid = (c.bounds[1]+c.bounds[3])/2
                    stroke = max(x for x, y in c.points if abs(y-mid) < 5)-c.bounds[0]
                assert abs(stroke-ring) <= 10, (name, w, stroke, ring)
            else:
                # Fraction and percent components may move, never stretch.
                original = outline(originals, name)
                for a, b in zip(parts, original.contours, strict=True):
                    assert abs(width(a)-width(b)) <= 1
                    assert max(abs(a.bounds[i]-b.bounds[i]) for i in (1, 3)) <= 1
            path.simplify()
            contours = [c.clockwise for c in path.contours if c.area > 5]
            assert (len(contours)-sum(contours), sum(contours)) == expected, (name, w)
        assert abs(stems[0]-stems[1]) <= 1
    print("Optical weights, spacing and counters of eight Outfit signs verified")


def symbols(font, fork):
    # Include the eight unencoded punctuation, figure and arrow alternates.
    names = set(font.getGlyphOrder()) - set(fork.getGlyphOrder())
    names -= {n for cp, n in font.getBestCmap().items() if is_hangul(cp)}
    names -= {n+HEAVY for n in WON}
    assert len(names) == 206
    cmap = font.getBestCmap()
    notes = {cmap[ord(c)]: holes for c, holes in zip(NOTES, (1, 1, 2, 3), strict=True)}
    circled = {cmap[ord(c)] for c in CIRCLED}
    assert len(circled) == len(CIRCLED)
    letters = {cmap[cp]: char for cp, char in (ALPHABET | NEGATIVES).items()}
    korean = {cmap[cp]: text for cp, text in KOREAN.items()}
    reverse = {cmap[cp] for cp in NEGATIVES}
    topology_at_light, areas = {}, {}
    for w in range(100, 901, 10):
        glyphs = font.getGlyphSet(location={"wght": w})
        rings = []
        discs = []
        h = pathops.Path()
        glyphs["H"].draw(h.getPen())
        left, _, right, _ = next(h.contours).bounds
        stem = 3+.88*(right-left)
        for base in sorted(names | circled):
            name = base+HEAVY if base in WON and w >= 600 else base
            path = pathops.Path()
            glyphs[name].draw(path.getPen())
            if name in circled or name in reverse:
                contours = list(path.contours)
                assert glyphs[name].width == 1000, (name, w)
                outer, inner = contours[:2]
                discs.append((tuple(outer.verbs), tuple(outer.points)))
                if name in circled:
                    rings.append((tuple(inner.verbs), tuple(inner.points)))
                if name in letters or name in korean:
                    # The ring is slightly taller than wide. The inscribed
                    # circle gives a quick, conservative clearance bound.
                    start = 1 if name in reverse else 2
                    frame = contours[start-1]
                    l, b, r, t = frame.bounds
                    radius = max(hypot(x-(l+r)/2, y-(b+t)/2)
                                 for c in contours[start:] for x, y in c.points)
                    if radius > min(r-l, t-b)/2-25:
                        # Check the actual 25-unit margin at the curved edge.
                        margin = pathops.Path()
                        margin.addPath(frame)
                        margin.stroke(50, pathops.LineCap.ROUND_CAP, pathops.LineJoin.ROUND_JOIN, 4)
                        for c in contours[start:]:
                            assert all(frame.contains(p) for p in c.points), (name, w)
                            overlap = pathops.op(c, margin, pathops.PathOp.INTERSECTION)
                            assert not overlap.verbs, (name, w, overlap.area)
                if name in korean:
                    text = korean[name]
                    body = contours[2:]
                    left = min(c.bounds[0] for c in body)
                    if text in ("ㄹ", "라"):
                        assert sum(x == left for c in body[:2] for x, y in c.points) == 6, (name, w)
                    mid = (left+max(c.bounds[2] for c in body))/2
                    if text == "주의":
                        assert abs(mid-490.5) <= 1, (name, w, mid)
                    if text in SYLLABLE_X:
                        assert abs(mid-500-SYLLABLE_X[text]) <= 1, (name, w, mid)
                        initial_top = max(c.bounds[3] for c in body[:-2])
                        assert initial_top <= body[-2].bounds[3], (name, w)
                    side = inner.bounds[0]-outer.bounds[0]
                    if text in SYLLABLE_X or text == "우":
                        # Allow more room inside the ring above Medium.
                        x0, _, x1, _ = body[-2].bounds
                        assert min(side-2, 70+(w-500)*.06) <= x1-x0 <= side+3, (name, w, x1-x0)
                    if len(text) == 2:
                        # The long verticals of ㅏ in 참고 and ㅣ in 주의.
                        # Limit growth where the counters become very small.
                        x0, _, x1, _ = body[4 if text == "참고" else 7].bounds
                        assert min(.8*side, 57+(w-500)*.01) <= x1-x0 < side, (name, w, x1-x0)
                        if text == "참고":
                            assert body[3].bounds[3] <= body[4].bounds[3], (name, w)
                            assert body[4].bounds[2] == body[6].bounds[2], (name, w)
                            _, y0, _, y1 = body[7].bounds
                            assert y1-y0 >= 25 and body[8].bounds[0]-body[10].bounds[2] >= 17
                        else:
                            l, _, r, _ = body[5].bounds
                            assert r-l >= 35 and x0-body[8].bounds[2] >= 16
                if "uni2469" <= name <= "uni246E":
                    # Two paths form the 1. Check the clearance to the
                    # second figure independently of its contour count.
                    gap = (min(c.bounds[0] for c in contours[4:])
                           - max(c.bounds[2] for c in contours[2:4]))
                    lo, hi = (64, 68) if name == "uni246A" else (46, 54)
                    assert lo-1 <= gap <= hi+1, (name, w, gap)
                if w <= 400 and name in {"uni2460", "uni246A"}:
                    # Both ① and ⑪ begin with the upright of Outfit's one.
                    left, _, right, _ = contours[2].bounds
                    side = (inner.bounds[0]-outer.bounds[0]+outer.bounds[2]-inner.bounds[2])/2
                    assert abs(side-(right-left)) <= 2, (name, w, side, right-left)
            elif name in notes:
                parts = list(path.contours)
                for head in parts[:2 if notes[name] == 1 else 4:2]:
                    a, b = head.points[-2:]
                    assert abs((b[0]-a[0])-stem) <= 2, (name, w, a, b)
            elif name == "uni26A0":
                outer, inner, stem, dot = path.contours
                assert glyphs[name].width == 1000
                assert outer.verbs.count(pathops.PathVerb.LINE) == 2  # third edge closes the path
                assert (500, outer.bounds[3]) in outer.points
                assert dot.bounds[1]-inner.bounds[1] >= 53
                assert stem.bounds[1]-dot.bounds[3] >= 36
            path.simplify()
            parts = [c.clockwise for c in path.contours if c.area > 5]
            profile = (len(parts)-sum(parts), sum(parts))
            expected = topology_at_light.setdefault(base, profile)
            if base in WON:
                expected = (1, 3) if w < 600 else (1, 0)
            elif name in notes:
                expected = (1, notes[name])
            elif "uni2460" <= name <= "uni246E":
                number = int(name[3:], 16) - 0x245F
                expected = (2+int(number >= 10), 1+{6: 1, 8: 2, 9: 1, 10: 1}.get(number, 0))
            elif name in letters:
                c = letters[name]
                holes = 2 if c == "B" else int(c in "ADOPQRabdegopq")
                expected = (1+holes, 1) if name in reverse else (2+int(c in "ij"), 1+holes)
            elif name in korean:
                # Count separate pieces and counters including the enclosure.
                text = korean[name]
                if len(text) == 2:
                    expected = (6, 2)
                else:
                    pieces = (1 if text in JAMO else 2) + int(text in "ㅎ하")
                    expected = (1+pieces, 1+int(text in "ㅁㅂㅇㅍㅎ마바아파하우"))
            elif name in circled:
                expected = (2, 1)
            elif name == "uni26A0":
                expected = (3, 1)  # triangular frame, separate stem and dot
            elif name == "twodotenleader":
                expected = (2, 0)
            assert profile == expected, (name, w, profile, expected)
            # For a knockout the white letter gains weight inside the disc.
            area = outer.area-path.area if name in reverse else path.area
            if w == 710:
                areas[base] = area
            if w == 900:
                # Merely repeating the 710 outlines with the 900 scale
                # increases ink area by only 2.5%.
                assert area > areas[base]*1.03, (name, areas[base], area)
        assert len(rings) == len(circled) and len(set(rings)) == 1, w
        assert len(discs) == len(circled | reverse) and len(set(discs)) == 1, w
    print(f"{len(names)} signs and alternates, {len(circled)} rings and {len(reverse)} discs at 81 weights")


def check_arms(cp, g, layers, lead, stems):
    """Equal x coordinates at all peaks also guarantee equal interpolated lengths."""
    arms = medial_arms(cp, g, layers[0][0])
    for (weight, *_), (points, _) in zip(FIT, layers, strict=True):
        shape = outline(g, points, 0, lead) if lead else None
        span = []
        shaft = [points[i][0] for i in stems[0]]
        for arm in arms:
            x, y = zip(*(points[i] for i in arm))
            assert len(arm) == 4 and len(set(x)) == len(set(y)) == 2, (chr(cp), weight)
            inside, outside = arm_limits(shape, min(y), max(y)) if lead else (0, 0)
            assert inside < min(x) < min(shaft) < max(x) < max(shaft), (chr(cp), weight)
            if lead and weight <= 280 and jamo(cp)[0] in "ㄱㄲㅋ":
                assert min(x) > outside, (chr(cp), weight)
            span.append((min(x), max(x)))
        assert span[0] == span[1], (chr(cp), weight, span)
    return arms


def check_rieul(cp, glyph, layers):
    edges = list(rieul_edges(cp, glyph, layers[1][0]))
    for points, _ in layers:
        for stem, edge in edges:
            assert all(points[i][0] == points[stem][0] for i in edge), chr(cp)
    return edges


def normal_widths(inside, outside):
    """Intersect normals of the inner curve with a fine polyline on the outer one."""
    line = [outside[0]]
    for i in range(1, len(outside)-1):
        a, b, c = outside[i-1:i+2]
        a = (a+b)/2 if i > 1 else a
        c = (b+c)/2 if i < len(outside)-2 else c
        for j in range(1, 17):
            t = j/16
            line.append((1-t)**2*a + 2*t*(1-t)*b + t*t*c)
    for pt, normal, *_ in samples(inside):
        # Rotate into coordinates parallel and perpendicular to the normal.
        last = (line[0]-pt)*normal.conjugate()
        for other in line[1:]:
            end = (other-pt)*normal.conjugate()
            if last.imag*end.imag <= 0 and last.imag != end.imag:
                t = last.imag/(last.imag-end.imag)
                yield abs(last.real + (end.real-last.real)*t)
                break
            last = end


def check_thin_curves(cp, glyph, thin, first, stop, letter):
    rings = []
    for i in range(first, stop):
        start = glyph.endPtsOfContours[i-1]+1 if i else 0
        end = glyph.endPtsOfContours[i]+1
        flags = ''.join(str(t & 1) for t in glyph.flags[start:end])
        if '0' not in flags or flags == '10010011001001':
            continue
        pts = [complex(x, y) for x, y in thin[start:end]]
        if flags.startswith('0'):
            rings.append((flags, pts))
            continue
        branch = letter not in "ㄱㄲㅋ" and flags in BRANCH
        for outer, inner in arms(flags, pts, branch):
            if pts[outer[-1]].imag > pts[inner[-1]].imag:
                outer, inner = inner, outer
            a, b = ([pts[k] for k in edge] for edge in (outer, inner))
            assert 31 <= abs(a[0].real-b[0].real) <= 33, (chr(cp), letter)
            if flags[inner[-2]] == '1':
                b.pop()
            widths = list(normal_widths(b, a))
            assert len(widths) >= 5 and 27 <= min(widths) <= max(widths) <= 35, (chr(cp), letter, widths)
    assert len(rings) == (2 if letter in "ㅇㅎㄶㅀ" else 0), (chr(cp), letter)
    if rings:
        (f, inner), (g, outer) = sorted(rings, key=lambda r: max(z.real for z in r[1]))
        arcs = [[outer[k] for k in indices] for indices in quarters(g)]
        for indices in quarters(f):
            b = [inner[k] for k in indices]
            a = min(arcs, key=lambda arc: abs(arc[0]-b[-1])+abs(arc[-1]-b[0]))
            side = abs(a[0].real-a[1].real) < 3
            assert abs(abs(a[0]-b[-1])-(33 if side else 30)) <= 1, (chr(cp), letter)
            widths = list(normal_widths(b, a))
            assert len(widths) >= 5 and 27 <= min(widths) <= max(widths) <= 35, (chr(cp), letter, widths)


def joined_layers(cp, font, name, glyph, cuts, source):
    """Check fitted edges in the exported font, including rounding peaks."""
    out = dict(zip(KNOTS, layers_at(font, name, KNOTS), strict=True))
    layers = [out[w] for w in DESIGN_WEIGHTS]
    refs = [place(p, width, *row[1:]) for (p, width), row in zip(source, FIT[1:-1], strict=True)]
    for stem, edge in check_rieul(cp, glyph, layers):
        for p, _ in refs:
            for idx in edge:
                p[idx] = p[stem][0], p[idx][1]
    points = [p for p, _ in refs]
    thin = out[100][0]
    bars = [bar for a, b in zip(cuts, cuts[1:]) for bar in horizontal_bars(glyph, points[0], a, b)]
    letters = jamo(cp) if cp in HANGUL else chr(cp)
    for letter, a, b in zip(letters, cuts, cuts[1:]):
        check_thin_curves(cp, glyph, thin, a, b, letter)
        for left, right in straight_stems(glyph, points[0], a, b):
            assert 31 <= thin[right][0]-thin[left][0] <= 33, (chr(cp), letter)
        # Include short vowel feet with sloping sides in the reference.
        if letter in "ㅏㅐㅑㅒㅓㅔㅕㅖㅗㅘㅙㅚㅛㅜㅝㅞㅟㅠㅡㅢㅣ":
            for i in range(a, b):
                start = glyph.endPtsOfContours[i-1]+1 if i else 0
                end = glyph.endPtsOfContours[i]+1
                x, y = zip(*thin[start:end])
                if max(y)-min(y) >= 80:
                    assert len(set(x)) == 2 and 31 <= max(x)-min(x) <= 33, (chr(cp), x)
    assert len(bars) == sum(BAR_COUNTS[j] for j in letters), (chr(cp), len(bars))
    for upper, lower in bars:
        top, bottom = limits(thin, upper, 1), limits(thin, lower, 1)
        assert top[0] == top[1] and bottom[0] == bottom[1], (chr(cp), top, bottom)
        assert top[0]-bottom[0] in (28, 29), (chr(cp), top, bottom)
    for parts, edges in join_groups(glyph, cuts, points[0]):
        for _, u, _, v, axis in corners(edges, points):
            for w, (p, _) in out.items():
                lo, hi = limits(p, u+v, axis)
                assert hi == lo, (chr(cp), w, u, v, lo, hi)
        for tip, bar, axis, sign in caps(parts, edges, points[0]):
            for w, (p, _) in out.items():
                lo, hi = limits(p, bar, axis)
                for idx in tip:
                    x = p[idx][axis]
                    inside = lo < x <= hi if sign > 0 else lo <= x < hi
                    assert inside, (chr(cp), w, tip, bar, x, lo, hi)
    if cp in HANGUL:
        vowel = jamo(cp)[1]
        pieces = 3 if vowel == "ㅞ" else 2 if vowel in "ㅘㅙㅚㅝㅔㅟㅢㅖ" else 1
        for w, (p, _) in out.items():
            actual = topology(glyph, p, cuts[1], cuts[2])
            assert actual == (pieces, int(vowel == "ㅒ")), (chr(cp), w, actual)
    fit_joins(glyph, cuts, refs)
    return layers, refs


def hangul(font, suite):
    for cp in (*range(0x3131, 0x3164), 0x321C):
        n = font.getBestCmap()[cp]
        g = font["glyf"][n]
        src = masters(suite, n)
        dst, _ = joined_layers(cp, font, n, g, (0, g.numberOfContours), src)
        if chr(cp) in "ㅕㅖ":
            shafts = sorted(straight_stems(g, dst[1][0], 0, g.numberOfContours),
                            key=lambda pair: dst[1][0][pair[0]][0])
            check_arms(cp, g, dst, 0, shafts)
        for k in (0, -1):
            old = topology(g, src[k][0], 0, g.numberOfContours)
            expected = (2, 0) if chr(cp) == "ㅝ" else old
            assert expected == topology(g, dst[k][0], 0, g.numberOfContours), (chr(cp), k)
    separated = 0
    for cp in HANGUL:
        n = font.getBestCmap()[cp]
        g = font["glyf"][n]
        source = masters(suite, n)
        stems = uprights(cp, g, source[0][0])
        i, j = boundaries(cp, g.numberOfContours)
        layers, refs = joined_layers(cp, font, n, g, (0, i, j, g.numberOfContours), source)
        lead = i - int(chr(cp) == "껴")
        arms = check_arms(cp, g, layers, lead, stems) if jamo(cp)[1] in "ㅕㅖ" else ()
        for k, (expected, advance) in enumerate(refs, 1):
            actual, actual_advance = layers[k]
            assert actual_advance == hangul_advance(DESIGN_WEIGHTS[k]), (chr(cp), k)
            cut = (advance-actual_advance)//2
            expected = [(x-cut, y) for x, y in expected]
            for arm in arms:
                # The horizontal reach can change, but keep the source's y range.
                ys = [expected[idx][1] for idx in arm]
                for idx in arm:
                    y = expected[idx][1]
                    expected[idx] = actual[idx][0], max(ys) if y == max(ys) else min(ys)
            assert expected == actual, (chr(cp), k)
        for points, width in layers:
            top = max(y for _, y in points[:g.endPtsOfContours[lead-1]+1])
            for ids in stems:
                next_top = max(points[k][1] for k in ids)
                assert top <= next_top, (chr(cp), top, next_top)
                top = next_top
        for a, b in ((0, i), (i, j), (j, g.numberOfContours), (0, g.numberOfContours)):
            if a == b:
                continue
            assert topology(g, source[-1][0], a, b) == topology(g, layers[-1][0], a, b), chr(cp)
            if a == 0 and b == g.numberOfContours:
                continue
            for left, right in straight_stems(g, layers[1][0], a, b):
                thin, black = (layers[k][0][right][0]-layers[k][0][left][0] for k in (0, -1))
                assert 116 <= black <= 180, (chr(cp), black)
                if chr(cp) == "로":
                    assert 32 <= thin <= 33 and 170 <= black <= 172
            src = topology(g, source[0][0], a, b)
            dst = topology(g, layers[0][0], a, b)
            if src != dst:
                if a == i and jamo(cp)[1] in "ㅗㅜㅟ":
                    # A disconnected short upright in the source now meets its bar.
                    assert src == (dst[0]+1, 0) and dst[1] == 0, chr(cp)
                    continue
                # The two distinct members of ㅄ may separate at Thin.
                assert a == j and jamo(cp)[2] == "ㅄ" and (src, dst) == ((1, 1), (2, 1)), chr(cp)
                separated += 1
    print(f"Hangul geometry verified, {separated} instances of ㅂ and ㅅ separating at Thin")


def check_advances():
    """Keep the same advance for every syllable, including between peaks."""
    face = hb.Font(hb.Face(TTF.read_bytes()))
    gids = [face.get_nominal_glyph(cp) for cp in (*HANGUL, *range(0x3131, 0x3164))]
    widths = {}
    for weight in range(100, 901):
        face.set_variations({"wght": weight})
        advances = {face.get_glyph_h_advance(gid) for gid in gids}
        assert len(advances) == 1, (weight, advances)
        widths[weight] = advances.pop()
        assert widths[weight] == round(815 + 4*(weight-100)/100), (weight, widths[weight])
    named = [widths[w] for w in WEIGHTS]
    assert named == list(range(815, 848, 4)), named
    print("11,172 syllable and 51 jamo advances at 801 weights verified", named)


def check_alignment():
    """Transfer the original Hangul relationship to the actual Outfit letters."""
    suite = hb.Font(hb.Face((SOURCES / "SUITE-2.040.ttf").read_bytes()))
    result = hb.Font(hb.Face(TTF.read_bytes()))

    def edges(face, cp):
        box = face.get_glyph_extents(face.get_nominal_glyph(cp))
        return box.y_bearing + box.height, box.y_bearing

    # Comparing all Suifite syllables to only the original 2,668 would bias
    # the sample towards syllables with complex final consonants.
    shared = [cp for cp in HANGUL if edges(suite, cp) != (0, 0)]
    assert len(shared) == 2668

    def profile(face):
        boxes = [edges(face, cp) for cp in shared]
        return median(t-b for b, t in boxes), median((b+t)/2 for b, t in boxes)

    def span(face, chars):
        return [median(axis) for axis in zip(*(edges(face, ord(c)) for c in chars))]

    print("wght   height   centre   relative to H   offset from H")
    for weight in range(100, 901, 10):
        suite.set_variations({"wght": max(300, weight)})
        result.set_variations({"wght": weight})
        ref_height, ref_center = profile(suite)
        heights, centers = [], []
        # Project from each pair of baseline / top landmarks separately.
        # Treat the ten figures as a single group, with no extra weight.
        for chars in ("H", "O", "x", "0123456789"):
            a, b = span(suite, chars)
            c, d = span(result, chars)
            scale = (d-c)/(b-a)
            heights.append(ref_height*scale)
            centers.append(c+(ref_center-a)*scale)
        height, center = profile(result)
        lo, hi = span(result, "H")
        if weight in WEIGHTS:
            print(f"{weight}   {height:7.1f}  {center:7.1f}        {height/(hi-lo):6.1%}      "
                  f"{center-(lo+hi)/2:+6.1f}")
        assert abs(height-median(heights)) <= 4, (weight, height, heights)
        assert abs(center-median(centers)) <= 2, (weight, center, centers)


def report(font):
    # Compare the two directions of the round strokes separately, as in astr.
    print("wght   ㅇ side / top    O,o,0 side / top     ratio")
    for weight in WEIGHTS:
        glyphs = font.getGlyphSet(location={"wght": weight})

        def thickness(char):
            name = font.getBestCmap()[ord(char)]
            from fontTools.pens.recordingPen import RecordingPen
            pen = RecordingPen()
            glyphs[name].draw(pen)
            boxes, coords = [], []
            for op, args in pen.value:
                if op == "closePath":
                    if len(coords) > 8:
                        x, y = zip(*coords)
                        boxes.append((max(x)-min(x), max(y)-min(y)))
                    coords = []
                else:
                    coords.extend(p for p in args if p is not None)
            assert len(boxes) == 2
            return [abs(a-b)/2 for a, b in zip(*boxes)]

        left, top = (mean(column) for column in zip(*(thickness(c) for c in "아으의이")))
        side, cap = (mean(column) for column in zip(*(thickness(c) for c in "Oo0")))
        print(f"{weight}   {left:5.1f} / {top:5.1f}     {side:5.1f} / {cap:5.1f}          "
              f"{sqrt(left*top/(side*cap)):.3f}")


if __name__ == "__main__":
    font, fork, release, suite = map(TTFont, (TTF, FORK, RELEASE, HANGUL_SOURCE))
    default_instance(font)
    tables(font, fork, release, suite)
    shaping(font)
    won(font)
    marks(font, fork)
    symbols(font, fork)
    check_advances()
    check_alignment()
    report(font)
    hangul(font, suite)
