"""Latin letters and Korean text in the full-size Suifite enclosure."""

from functools import partial
from string import ascii_lowercase, ascii_uppercase

import pathops
from fontTools.misc.bezierTools import splitQuadraticAtT
from fontTools.pens.boundsPen import ControlBoundsPen
from fontTools.pens.transformPen import TransformPen
from fontTools.ttLib.tables._c_m_a_p import CmapSubtable

from hangul import inset, round_shape
from symbols import build_sign, line

LETTERS = {**dict(enumerate(ascii_uppercase, 0x24B6)),
           **dict(enumerate(ascii_lowercase, 0x24D0))}
ITALICS = {0x1F12B: "C", 0x1F12C: "R"}
NEGATIVES = dict(enumerate(ascii_uppercase, 0x1F150))
PHONOGRAM = 0x2117
JAMO = "ㄱㄴㄷㄹㅁㅂㅅㅇㅈㅊㅋㅌㅍㅎ"
KOREAN = dict(enumerate((*JAMO, *"가나다라마바사아자차카타파하", "참고", "주의", "우"), 0x3260))

# Optical centres relative to the centre of the ring, in font units.
OFFSETS = {
    "A": (0, 18), "B": (7, 0), "C": (-12, 0), "D": (12, 0),
    "E": (6, 0), "F": (21, -12), "G": (-3, 0), "J": (-18, 6),
    "K": (6, 0), "L": (24, 12), "P": (20, -9), "Q": (-2, 16),
    "R": (5, 0), "T": (0, -14), "U": (0, -4), "V": (0, -18),
    "W": (0, -18), "Y": (0, -16),
    "a": (-6, 0), "b": (11, 8), "c": (-8, 0), "d": (-11, 8),
    "e": (-2, 0), "f": (-12, -6), "g": (-4, -17), "h": (7, 9),
    "j": (-39, 4), "k": (10, 9), "p": (11, -10), "q": (-11, -10),
    "r": (19, -7), "t": (-5, 0), "u": (0, -3), "v": (0, -9),
    "w": (0, -8), "y": (5, -10),
    "ㄱ": (-16, -17), "ㄴ": (20, 19), "ㄷ": (12, 0), "ㄹ": (2, 0),
    "ㅂ": (0, 8), "ㅅ": (0, 18), "ㅈ": (0, -5), "ㅊ": (0, 12),
    "ㅋ": (-14, -14), "ㅌ": (7, 0), "ㅎ": (0, 9), "우": (0, -10),
}

# Keep each ㅏ syllable at its Light optical centre throughout the axis.
# Values are horizontal offsets from the centre of the enclosure.
SYLLABLE_X = {
    "가": 6, "나": 12, "다": 17, "라": 14, "마": 17, "바": 17, "사": 3,
    "아": 9, "자": 7, "차": 7, "카": 10, "타": 18, "파": 14, "하": 11,
}


def bounds(glyph):
    pen = ControlBoundsPen(None)
    glyph.draw(pen)
    return pen.bounds


def proportions(letter, cap, glyphs, index, negative):
    """Use common cap and x heights, allowing overshoot on round letters."""
    if letter.isupper():
        height = bounds(glyphs["H"])[3]
        scale = .61*cap/height
        if letter == "C":
            _, y0, _, y1 = bounds(glyphs["C"])
            scale = .64*cap/(y1-y0)
        if negative:
            scale *= 1.06
        elif letter in "AKX":
            scale *= (1, 1, .945 if letter == "X" else .96)[index]
        elif letter == "M":
            scale *= (1, .98, .93)[index]
        elif letter == "W":
            scale *= (.98, .96, .90)[index]
    else:
        scale = (.475, .469, .455)[index]*cap/bounds(glyphs["x"])[3]
        if letter == "j":
            y0, y1 = bounds(glyphs["j"])[1::2]
            scale = .79*cap/(y1-y0)
        elif letter in "bdhkpq":
            scale *= (1, 1, .97)[index]
    sx = scale
    if letter == "W":
        sx *= .95 if negative else (.97, .90, .815)[index]
    elif letter in "mw":
        sx *= (1, .98, .92)[index]
    return sx, scale


def knockout(pen, letter, glyph):
    # A cutout must be a union before reversing the winding. Otherwise each
    # intersection of two white strokes would turn back into a black island.
    path = pathops.Path()
    glyph.draw(path.getPen())
    path.simplify(clockwise=True, keep_starting_points=True)
    for contour in path.contours:
        # Above Medium the tail of Q crosses two fewer quadratic segments.
        # Split the adjacent arcs to keep the interpolation points compatible.
        split = letter == "Q" and not contour.clockwise and len(contour.verbs) == 17
        for i, (verb, points) in enumerate(contour):
            if verb == pathops.PathVerb.MOVE:
                pen.moveTo(*points)
            elif verb == pathops.PathVerb.LINE:
                pen.lineTo(*points)
            elif verb == pathops.PathVerb.QUAD:
                if split and i in (2, 14):
                    for _, control, end in splitQuadraticAtT(last, *points, .5):
                        pen.qCurveTo(control, end)
                else:
                    pen.qCurveTo(*points)
            else:
                assert verb == pathops.PathVerb.CLOSE
                pen.closePath()
            if points:
                last = points[-1]


def draw_letter(pen, get, put, index, *, letter, sources, negative, italic):
    put("uni2460", end=1 if negative else 2)
    cap = get("H")[0][0][1]
    glyphs = sources[index]
    sx, sy = proportions(letter, cap, glyphs, index, negative)
    left, bottom, right, top = bounds(glyphs[letter])
    x, y = OFFSETS.get(letter, (0, 0))
    if italic and letter == "R":
        x += 20
    shear = .18*sy if italic else 0
    dx = 500+x-sx*(left+right)/2-shear*(bottom+top)/2
    dy = cap/2+y-sy*(bottom+top)/2
    target = TransformPen(pen, (sx, 0, shear, sy, dx, dy))
    if letter == "I":
        # Short bars distinguish capital I from lowercase l at icon sizes.
        a, b = left-112, right+112
        t = .81*(right-left)
        outline = [(a, bottom), (b, bottom), (b, bottom+t), (right, bottom+t),
                   (right, top-t), (b, top-t), (b, top), (a, top),
                   (a, top-t), (left, top-t), (left, bottom+t), (a, bottom+t)]
        line(target, outline[::-1] if negative else outline)
    elif negative:
        knockout(target, letter, glyphs[letter])
    elif letter == "W":
        # Compensate for the narrower fit of the four diagonals.
        points, _ = get("W", (54, 27))
        gain = (1, 6, 10)[index]
        line(target, inset(points, "", gain, gain, miter_floor=.24))
    else:
        glyphs[letter].draw(target)
    return 1000


def add_letters(font):
    """Append new glyphs without moving the existing glyph IDs."""
    def sources(weights):
        return [font.getGlyphSet(location={"wght": w}) for w in weights]

    # Small letters need extra weight at Thin. The cutouts in a solid disc
    # need enough space for the white strokes and the black counters alike.
    capitals = sources((154, 527, 900))
    small = sources((135, 510, 860))
    reverse = sources((255, 520, 790))
    cmap = dict(font.getBestCmap())
    for cp, letter in ({PHONOGRAM: "P"} | LETTERS | ITALICS | NEGATIVES).items():
        if cp in cmap:
            continue  # Ⓝ and ⓘ are part of the SUITE repertoire.
        name = f"uni{cp:04X}" if cp <= 0xFFFF else f"u{cp:X}"
        negative = cp in NEGATIVES
        family = reverse if negative else small if letter.islower() else capitals
        draw = partial(draw_letter, letter=letter, sources=family,
                       negative=negative, italic=cp in ITALICS)
        build_sign(font, name, draw, (0, 1, 2))
        cmap[cp] = name

    # Keep the BMP subtables for older clients and supply the supplementary
    # plane characters in full Unicode subtables on both platforms.
    for table in font["cmap"].tables:
        assert table.isUnicode() and table.format == 4
        table.cmap = {cp: n for cp, n in cmap.items() if cp <= 0xFFFF}
    for platform, encoding in ((0, 4), (3, 10)):
        table = CmapSubtable.newSubtable(12)
        table.platformID, table.platEncID, table.language = platform, encoding, 0
        table.cmap = cmap.copy()
        font["cmap"].tables.append(table)


def korean_part(pen, glyph, transform, char, index):
    """Add ink at icon size while keeping openings between adjacent strokes."""
    start = len(pen.endPts)
    glyph.draw(TransformPen(pen, transform))
    if index == 0 or (char in JAMO and char != "ㅎ"):
        return

    def adjust(first, stop, dx=0, dy=0, *, grow=(0, 0)):
        # Apply the same operation to both windings. This keeps the skeleton
        # of a stroke fixed while its outer edge and counter move apart.
        for i in range(start+first, start+stop):
            a, b = pen.endPts[i-1]+1, pen.endPts[i]+1
            points = pen.points[a:b]
            if any(grow):
                gx, gy = grow
                if len(points) == 4 or len(points) > 16:
                    points = round_shape(points, -gx, -gy)
                else:
                    points = inset(points, "", -gx, -gy)
            pen.points[a:b] = [(u+dx, v+dy) for u, v in points]

    def edge(contour, axis, shift=0):
        """Read or move the right or top edge of a rectangular stroke."""
        i = start + contour
        indices = range(pen.endPts[i-1]+1, pen.endPts[i]+1)
        high = max(pen.points[j][axis] for j in indices)
        if shift:
            for j in indices:
                x, y = pen.points[j]
                if pen.points[j][axis] == high:
                    pen.points[j] = (x, y+shift) if axis else (x+shift, y)
        return high

    if char in "참고주의":
        # Preserve the height of the counter in 참 and the space between
        # the two syllables. Use the available space below ㅁ, ㅜ and ㅡ.
        x, y = (4, 3) if index == 1 else (6, 4)
        if char == "참":
            adjust(0, 2, -9, 4+y, grow=(x*.8, y*.75))
            adjust(2, 3, -9, 4-y, grow=(0, y))
            adjust(3, 4, -9, 4, grow=(x, y))
            adjust(4, 5, 6+2*x, 4, grow=(x, 0))
            adjust(5, 6, 6+2*x, 4, grow=(0, y))
            adjust(6, 7, dy=-6-y, grow=(x, y))
            adjust(7, 8, dy=-6-y, grow=(x, 0))
            # Follow the right edge of ㅏ without thickening the wall of ㅁ.
            gap = edge(4, 0) - edge(6, 0)
            edge(6, 0, gap)
            edge(7, 0, gap)
            edge(4, 1, max(0, edge(3, 1) - edge(4, 1)))
        elif char == "고":
            adjust(0, 1, dy=y, grow=(x, 0))
            adjust(1, 2, grow=(0, y))
            adjust(2, 3, dx=-x-2, grow=(x, 0))
            adjust(3, 4, dy=-1, grow=(0, y))
        elif char == "주":
            adjust(0, 2, dy=6+y, grow=(x, y*.75))
            adjust(2, 3, dy=6, grow=(0, y))
            adjust(3, 4, dy=-6-y, grow=(x, 0))
            adjust(4, 5, dy=-6-y, grow=(0, y))
        else:
            # Grow ㅣ to the left, away from the circle. Shorten ㅡ by
            # the same amount and keep the ㅇ counter open.
            adjust(0, 1, -1.5*x, y, grow=(x, y))
            adjust(1, 2, -1.5*x, y, grow=(x/2, y))
            adjust(2, 3, 5-x, grow=(x, 0))
            adjust(3, 4, -4-x, -y, grow=(-x, y))
        return

    if char == "ㅎ":
        adjust(0, 2, dy=4 if index == 1 else 9)
        adjust(2, 4, dy=-4 if index == 1 else -9)
        return

    x, y = (2, 2) if index == 1 else (7, 6)
    if char == "자" and index == 2:
        x, y = 5, 4  # the top bar is close to the ring
    end = len(pen.endPts)-start
    adjust(0, end, grow=(x, y))
    if char == "우":
        gap = y + (9 if index == 2 else 0)
        adjust(0, 2, dy=gap)
        adjust(2, 4, dy=-gap)
        return

    # The initial and ㅏ expand away from each other. Keep the two paths
    # of the vowel together and allow extra room for curved endings.
    gap = x
    if index == 2 and char in "사자차아하라파":
        gap += 11 if char in "사자차" else 5
    adjust(0, end-2, dx=-gap)
    adjust(end-2, end, dx=gap)
    if char == "파":
        space = x + (5 if index == 2 else 0)
        adjust(0, 1, dx=-space)
        adjust(1, 2, dx=space)
    elif char == "하":
        space = y + (8 if index == 2 else 3)
        adjust(0, 2, dy=-space)
        adjust(2, 4, dy=space)
        # Extend ㅏ to the tip of ㅎ and keep the taller body centred.
        rise = max(0, edge(3, 1) - edge(4, 1))
        edge(4, 1, rise)
        adjust(0, end, dy=-rise/2)


def draw_korean(pen, get, put, index, *, parts, glyphs, text):
    """Fit the edited Suifite contours after their Hangul weight mapping."""
    put("uni2460", end=2)
    centre = get("H")[0][0][1]/2
    shapes = [glyphs[index][name] for name in parts]
    if len(shapes) == 2:
        # Keep both syllables on a common baseline. 고 has no long upright
        # and needs the full line box of 참 for vertical alignment.
        sx = (.34, .33, .303 if text == "주의" else .308)[index]
        sy = (.425, .418, .405)[index]
        gap = (35, 32, 25)[index]
        boxes = [bounds(g) for g in shapes]
        # Keep the optical centre of 주의 at the Light position. The
        # upright of 의 moves out by five units at the two heavier masters.
        offset = ((12, 12, 6) if text == "참고" else (-9, -12, -12))[index]
        x = 500+offset-(sum(r-l for l, _, r, _ in boxes)*sx+gap)/2
        dy = centre-sy*(min(b[1] for b in boxes)+max(b[3] for b in boxes))/2
        for c, glyph, (left, _, right, _) in zip(text, shapes, boxes, strict=True):
            korean_part(pen, glyph, (sx, 0, 0, sy, x-sx*left, dy), c, index)
            x += (right-left)*sx+gap
    else:
        glyph, = shapes
        l, b, r, t = bounds(glyph)
        x, y = OFFSETS.get(text, (0, 0))
        if text in JAMO:
            scale = min((.90, .85, .755)[index], 472/(r-l), 449/(t-b))
        else:
            scale = (.57, .56, .53)[index]
            x += SYLLABLE_X.get(text, 0)
        dx, dy = 500+x-scale*(l+r)/2, centre+y-scale*(b+t)/2
        korean_part(pen, glyph, (scale, 0, 0, scale, dx, dy), text, index)
    return 1000


def add_circled_hangul(font):
    def sources(weights):
        return [font.getGlyphSet(location={"wght": w}) for w in weights]

    jamo = sources((100, 420, 880))
    three_bars = sources((100, 410, 795))
    syllables = sources((160, 550, 855))
    words = sources((278, 760, 900))
    cmap = font.getBestCmap()
    for cp, text in KOREAN.items():
        name = f"uni{cp:04X}"
        parts = [cmap[ord(c)] for c in text]
        if len(text) == 2:
            glyphs = words
        elif text in JAMO:
            glyphs = three_bars if text in "ㄹㅌ" else jamo
        else:
            glyphs = syllables
        draw = partial(draw_korean, parts=parts, glyphs=glyphs, text=text)
        build_sign(font, name, draw, (0, 1, 2))
        for table in font["cmap"].tables:
            table.cmap[cp] = name
