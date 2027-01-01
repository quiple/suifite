"""Combine the edited SUITE export with Fabrizio Schiavi's variable Outfit."""

from io import BytesIO

from fontTools.ttLib import TTFont

from paths import FORK, RELEASE, HANGUL_SOURCE, TTF, WOFF, LICENSE

from enclosed import add_circled_hangul, add_letters
from hangul import add_hangul, is_hangul
from layout import layout
from rebase import set_default
from symbols import add_signs, symbol
from web import css


def metadata(font, suite):
    names = font["name"]
    version = f"{suite['head'].fontRevision:.3f}"
    for record in names.names:
        if record.nameID:
            record.string = record.toUnicode().replace("Outfit", "Suifite")
    # IDs 6 and 17 used to name the Thin instance. Keep them for the new
    # default, and give Thin distinct names in both fvar and STAT.
    instances = {i.coordinates["wght"]: i for i in font["fvar"].instances}
    thin, regular = instances[100], instances[400]
    thin.subfamilyNameID = names.addName("Thin", platforms=((3, 1, 0x409), (3, 1, 0x412)))
    thin.postscriptNameID = regular.postscriptNameID
    regular.postscriptNameID = 6
    for value in font["STAT"].table.AxisValueArray.AxisValue:
        if value.AxisIndex == 0 and value.Value == 100:
            value.ValueNameID = thin.subfamilyNameID
    copyright = LICENSE.read_text(encoding="utf-8").split("\n\nThis Font Software")[0]
    english = {
        0: copyright,
        1: "Suifite", 2: "Regular", 3: f"{version};NONE;Suifite-Regular",
        4: "Suifite Regular",
        5: f"Version {version}",
        6: "Suifite-Regular",
        8: "Lee Minseo (이민서)",
        9: "Rodrigo Fuenzalida, Fabrizio Schiavi, Sun (SUNN), Lee Minseo (이민서)",
        10: ("Suifite pairs Outfit modified by Fabrizio Schiavi with Hangul based on SUITE. "
             "Hangul expansion, design adaptation and integration by Lee Minseo "
             "(이민서) <quiple@quiple.dev>."),
        11: "https://quiple.dev",
        12: "https://quiple.dev",
        13: "This Font Software is licensed under the SIL Open Font License, Version 1.1.",
        14: "https://openfontlicense.org/open-font-license-official-text/",
        17: "Regular", thin.postscriptNameID: "Suifite-Thin",
    }
    korean = {
        1: "스위핏", 2: "Regular", 4: "스위핏 Regular",
        8: "이민서 (Lee Minseo)", 9: "Rodrigo Fuenzalida, Fabrizio Schiavi, Sun (SUNN), 이민서",
        10: ("스위핏은 Fabrizio Schiavi가 수정한 Outfit과 SUITE를 바탕으로 만든 글꼴입니다. "
             "한글 확장, 자형 조정 및 결합은 이민서(Lee Minseo)가 작업했습니다. quiple@quiple.dev"),
        16: "스위핏", 17: "Regular", 256: "굵기",
    }
    for lang, records in ((0x409, english), (0x412, korean)):
        for key, value in records.items():
            names.setName(value, key, 3, 1, lang)
    font["head"].fontRevision = suite["head"].fontRevision
    font["head"].modified = max(font["head"].modified, suite["head"].modified)
    metrics = font["OS/2"]
    metrics.achVendID = "NONE"
    metrics.ulCodePageRange1 |= suite["OS/2"].ulCodePageRange1
    metrics.ulCodePageRange2 |= suite["OS/2"].ulCodePageRange2
    metrics.recalcUnicodeRanges(font)
    metrics.recalcAvgCharWidth(font)


def build():
    font = TTFont(FORK, recalcTimestamp=False)
    suite = TTFont(HANGUL_SOURCE)
    original = TTFont(RELEASE)
    # Decompile all indexed tables while the fork still has its original GIDs.
    for tag in font.keys()[1:]:
        font[tag]
    for f in (font, suite, original):
        assert f["head"].unitsPerEm == 1000
        assert [axis.axisTag for axis in f["fvar"].axes] == ["wght"]
        assert "avar" not in f
    names = set(font.getGlyphOrder())
    add_signs(font, suite)
    extra = set(suite.getBestCmap()) - set(font.getBestCmap())
    for cp in sorted(extra):
        name = suite.getBestCmap()[cp]
        assert name not in names
        if is_hangul(cp):
            add_hangul(font, suite, name)
        elif name not in font["glyf"]:
            symbol(font, suite, name)
        for table in font["cmap"].tables:
            assert table.isUnicode() and table.format == 4
            table.cmap[cp] = name
    add_letters(font)
    symbol(font, suite, "uni266B")
    for table in font["cmap"].tables:
        table.cmap[0x266B] = "uni266B"
    add_circled_hangul(font)
    layout(font, suite, original, names)
    # Round coordinates and variation regions exactly as encoded in a TTF
    # before sampling the existing instances.
    encoded = BytesIO()
    font.save(encoded)
    font = TTFont(encoded, recalcTimestamp=False)
    set_default(font)
    metadata(font, suite)
    for path in (TTF, WOFF):
        path.parent.mkdir(parents=True, exist_ok=True)
        if path == WOFF:
            font = TTFont(TTF, recalcTimestamp=False)
            font.flavor = "woff2"
        font.save(path)
        print(f"{len(font.getGlyphOrder())} glyphs · {path}", flush=True)
    axis = font["fvar"].axes[0]
    rule = css(f"{axis.minValue:g} {axis.maxValue:g}", WOFF.name)
    WOFF.with_suffix(".css").write_text(rule, encoding="utf-8")


if __name__ == "__main__":
    build()
