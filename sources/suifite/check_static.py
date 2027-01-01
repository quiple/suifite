"""Validate all desktop and web instances against the variable Suifite TTF."""

import pathops
import uharfbuzz as hb
from fontTools.ttLib import TTFont
from fontTools.varLib.instancer import setMacOverlapFlags

from check import CIRCLED, NOTES, REVERSED
from paths import TTF, WOFF, LICENSE, WEB
from static import CFF_UNION, FORMATS, path_for, styles
from symbols import CURRENCIES, HEAVY, WON
from web import css


def shape(face, text, features):
    buf = hb.Buffer()
    buf.add_str(text)
    buf.guess_segment_properties()
    hb.shape(face, buf, features)
    return [(g.codepoint, p.x_advance, p.x_offset, p.y_offset)
            for g, p in zip(buf.glyph_infos, buf.glyph_positions)]


def check_cff_joins(ttf, otf):
    """The CFF crossbars must stay filled under either contour fill rule."""
    def area(glyphs, name, rule):
        path = pathops.Path()
        glyphs[name].draw(path.getPen(glyphSet=glyphs))
        path.fillType = rule
        path.simplify()
        return path.area

    source, result = ttf.getGlyphSet(), otf.getGlyphSet()
    for name in CFF_UNION:
        expected = area(source, name, pathops.FillType.WINDING)
        for rule in (pathops.FillType.WINDING, pathops.FillType.EVEN_ODD):
            actual = area(result, name, rule)
            assert abs(expected - actual) < 1, (name, rule, expected, actual)


def check_instance(variable, reference, weight, style):
    ttf, otf, web = (TTFont(path_for(style, ext)) for ext in FORMATS)
    assert otf.sfntVersion == "OTTO" and "CFF " in otf
    assert "glyf" in ttf and "glyf" in web and web.flavor == "woff2"
    assert otf["CFF "].cff.fontNames == ["Suifite-" + style]
    check_cff_joins(ttf, otf)
    version = f"{reference['head'].fontRevision:.3f}"
    assert otf["CFF "].cff.topDictIndex[0].version == version
    for font in (ttf, otf, web):
        assert font.getBestCmap() == reference.getBestCmap()
        assert font.getGlyphOrder() == reference.getGlyphOrder()
        assert not {"fvar", "gvar", "HVAR", "avar", "STAT"}.intersection(font.keys())
        assert font["OS/2"].usWeightClass == weight
        assert bool(font["OS/2"].fsSelection & 32) == (weight == 700)
        names = font["name"]
        assert font["head"].fontRevision == reference["head"].fontRevision
        assert names.getDebugName(5) == f"Version {version}"
        assert names.getDebugName(3) == f"{version};NONE;Suifite-{style}"
        assert names.getDebugName(6) == "Suifite-" + style
        for lang, family in ((0x409, "Suifite"), (0x412, "스위핏")):
            assert str(names.getName(16, 3, 1, lang)) == family
            assert str(names.getName(17, 3, 1, lang)) == style
        for tag in ("GSUB", "GPOS", "GDEF", "BASE", "hmtx", "name", "cmap"):
            assert font.getTableData(tag) == ttf.getTableData(tag), (style, tag)
    for name in ttf.getGlyphOrder():
        assert ttf["glyf"][name].compile(ttf["glyf"]) == web["glyf"][name].compile(web["glyf"])
        if weight == 400:
            # An application with no variation support sees the base glyphs.
            assert reference["hmtx"][name] == ttf["hmtx"][name], name
            assert reference["glyf"][name].compile(reference["glyf"]) == ttf["glyf"][name].compile(ttf["glyf"]), name
    for base in CURRENCIES:
        # Verify defaults independently of whether a shaping engine calls rvrn.
        alternate = base + HEAVY
        assert (ttf["glyf"][base].coordinates == ttf["glyf"][alternate].coordinates) == (weight >= 600)
    assert ttf["hmtx"][WON[1]][0] == ttf["head"].unitsPerEm
    assert len(ttf["glyf"][WON[0]].endPtsOfContours) == (3 if weight >= 600 else 2)

    variable.set_variations({"wght": weight})
    cases = (
        ("Suifite AV To é office $¢Đ", {}),
        ("₩100 ￦100", {}),
        ("한₩￦글", {"fwid": True}),
        ("outfit ffi ft 1/2 1/4 3/4", {"dlig": True, "frac": True}),
        ("서울℠ Suifite™ ©® Ⓝⓘ ¼½¾ 50%", {}),
        (CIRCLED + REVERSED + NOTES + "⚠", {}),
        ("aegmnt 01 ₩→", {"ss01": True, "fwid": True, "ss18": True}),
        ("Il01", {"ss17": True}),
        ("10,234.5", {"tnum": True}),
        ("1234", {"subs": True}),
    )
    for ext in ("ttf", "otf"):
        face = hb.Font(hb.Face(path_for(style, ext).read_bytes()))
        for text, features in cases:
            baseline = shape(variable, text, features)
            result = shape(face, text, features)
            assert [v[0] for v in result] == [v[0] for v in baseline], (style, ext, text)
            for a, b in zip(result, baseline):
                assert max(abs(x-y) for x, y in zip(a[1:], b[1:])) <= 2, (style, ext, a, b)
        for cp in (*range(0xAC00, 0xD7A4), *map(ord, CIRCLED + REVERSED + NOTES + "℠™®⚠¼½¾%")):
            gid = face.get_nominal_glyph(cp)
            box, ref = face.get_glyph_extents(gid), variable.get_glyph_extents(gid)
            assert box and box.width > 0 > box.height
            assert max(abs(a-b) for a, b in zip(box, ref)) <= 2, (style, ext, chr(cp), box, ref)
            assert abs(face.get_glyph_h_advance(gid)-variable.get_glyph_h_advance(gid)) <= 1
    print(f"{weight} {style}: 11,172 syllables, currency, layout and naming verified", flush=True)


def main():
    reference = TTFont(TTF)
    # The static exporter sets these flags when pinning the last axis.
    # Match them before comparing the Regular outlines byte for byte.
    setMacOverlapFlags(reference["glyf"])
    variable = hb.Font(hb.Face(TTF.read_bytes()))
    instances = styles()
    assert [w for w, _ in instances] == list(range(100, 901, 100))
    for weight, style in instances:
        check_instance(variable, reference, weight, style)
    rules = [css(weight, path_for(style, "woff2").name) for weight, style in instances]
    assert (WEB / "Suifite.css").read_text(encoding="utf-8") == "\n".join(rules)
    assert WOFF.with_suffix(".css").read_text(encoding="utf-8") == css("100 900", WOFF.name)
    notice = LICENSE.read_text(encoding="utf-8").split("\n\nThis Font Software")[0]
    assert reference["name"].getDebugName(0) == notice


if __name__ == "__main__":
    main()
