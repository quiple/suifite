"""Pin each named Suifite instance and export TTF, TrueType WOFF2 and CFF OTF."""

from concurrent.futures import ProcessPoolExecutor
from copy import deepcopy

import pathops
from fontTools.fontBuilder import FontBuilder
from fontTools.pens.areaPen import AreaPen
from fontTools.pens.recordingPen import DecomposingRecordingPen
from fontTools.pens.reverseContourPen import ReverseContourPen
from fontTools.pens.t2CharStringPen import T2CharStringPen
from fontTools.ttLib import TTFont
from fontTools.varLib.instancer import instantiateVariableFont

from paths import FONTS, TTF, WEB
from symbols import CURRENCIES
from web import css

FORMATS = ("ttf", "otf", "woff2")
# In Core Text these CFF glyphs lose the overlapping ends of their crossbar
# or slash. Include both the composite accents and the standalone Ǎ and Ⓐ.
CFF_UNION = ("A", "Aacute", "Abreve", "uni01CD", "Acircumflex", "Adieresis",
             "Agrave", "Amacron", "Aogonek", "Aring", "Atilde", "uni24B6", "zero.ss17")


def styles():
    with TTFont(TTF) as font:
        return [(int(instance.coordinates["wght"]), font["name"].getDebugName(instance.subfamilyNameID))
                for instance in font["fvar"].instances]


def directory(extension):
    return WEB if extension == "woff2" else FONTS / extension


def path_for(style, extension):
    return directory(extension) / f"Suifite-{style}.{extension}"


def metadata(font, weight, style):
    # Legacy family/subfamily grouping links Regular and Bold. Typographic
    # family names group all nine weights in current desktop applications.
    del font["STAT"]
    names = font["name"]
    names.names = [r for r in names.names if r.nameID < 25 or r.nameID == 274]  # ss01
    postscript = "Suifite-" + style
    version = names.getDebugName(5).removeprefix("Version ")
    names.setName(f"{version};NONE;{postscript}", 3, 3, 1, 0x409)
    names.setName(postscript, 6, 3, 1, 0x409)
    for lang, family in ((0x409, "Suifite"), (0x412, "스위핏")):
        full = f"{family} {style}"
        values = {1: family if weight in (400, 700) else full,
                  2: "Bold" if weight == 700 else "Regular",
                  4: full, 16: family, 17: style}
        for key, value in values.items():
            names.setName(value, key, 3, 1, lang)
    os2 = font["OS/2"]
    os2.usWeightClass = weight
    os2.fsSelection &= ~0x60
    os2.fsSelection |= 0x20 if weight == 700 else 0x40
    font["head"].macStyle = int(weight == 700)
    os2.recalcAvgCharWidth(font)


def freeze_currency(font):
    # The instancer has already resolved the inclusive 600 boundary. Bake
    # its active lookup into the defaults for apps that never run rvrn.
    table = font["GSUB"].table
    feature = next(r.Feature for r in table.FeatureList.FeatureRecord if r.FeatureTag == "rvrn")
    for idx in feature.LookupListIndex:
        for subtable in table.LookupList.Lookup[idx].SubTable:
            for base, alternate in subtable.mapping.items():
                assert base in CURRENCIES
                font["glyf"][base] = deepcopy(font["glyf"][alternate])
                font["hmtx"][base] = font["hmtx"][alternate]


def to_cff(font):
    # Convert the actual static outlines, including composites, to cubic
    # Type 2 paths. Reverse each glyph as a whole when needed to preserve
    # counter winding and avoid seams at intersecting parts.
    glyphs = font.getGlyphSet()
    charstrings = {}
    for name in font.getGlyphOrder():
        path = DecomposingRecordingPen(glyphs)
        glyphs[name].draw(path)
        width = font["hmtx"][name][0]
        if name in CFF_UNION:
            merged = pathops.Path()
            path.replay(merged.getPen())
            merged.simplify(clockwise=False)
            # Preserve the fractional intersections along the diagonals.
            pen = T2CharStringPen(width, None, roundTolerance=0)
            merged.draw(pen)
        else:
            area = AreaPen(None)
            path.replay(area)
            pen = T2CharStringPen(width, None)
            path.replay(ReverseContourPen(pen) if area.value < 0 else pen)
        charstrings[name] = pen.getCharString()

    for table in ("glyf", "loca"):
        del font[table]
    font["head"].glyphDataFormat = 0
    font["head"].indexToLocFormat = 0
    font["post"].formatType = 3.0
    builder = FontBuilder(font=font)
    names = font["name"]
    info = {
        "FullName": names.getDebugName(4),
        "FamilyName": names.getDebugName(16),
        "Weight": names.getDebugName(17),
        "version": names.getDebugName(5).removeprefix("Version "),
        "Notice": " ".join(names.getDebugName(0).encode("ascii", "ignore").decode().replace("()", "").split()),
    }
    builder.setupCFF(names.getDebugName(6), info, charstrings, {})
    builder.setupMaxp()


def export(item):
    weight, style = item
    font = TTFont(TTF, recalcTimestamp=False)
    instantiateVariableFont(font, {"wght": weight}, inplace=True)
    metadata(font, weight, style)
    if weight >= 600:
        freeze_currency(font)
    ttf = path_for(style, "ttf")
    font.save(ttf)
    # Reopen the rounded TrueType instance so the three formats agree.
    web = TTFont(ttf, recalcTimestamp=False)
    web.flavor = "woff2"
    web.save(path_for(style, "woff2"))
    otf = TTFont(ttf, recalcTimestamp=False)
    to_cff(otf)
    otf.save(path_for(style, "otf"))
    print(f"{weight} {style} · TTF / OTF / WOFF2", flush=True)


def build():
    instances = styles()
    for ext in FORMATS:
        directory(ext).mkdir(parents=True, exist_ok=True)
    with ProcessPoolExecutor(max_workers=3) as workers:
        list(workers.map(export, instances))
    rules = [css(weight, path_for(style, "woff2").name) for weight, style in instances]
    (WEB / "Suifite.css").write_text("\n".join(rules), encoding="utf-8")


if __name__ == "__main__":
    build()
