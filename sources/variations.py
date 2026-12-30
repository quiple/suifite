"""Run via glyphs run. Recover local wght supports and TrueType IUP from the masters."""

import re
import sys
from pathlib import Path

from GlyphsApp import GSOFFCURVE, Glyphs
from fontTools.misc.fixedTools import floatToFixedToFloat
from fontTools.misc.roundTools import otRound
from fontTools.ttLib import TTFont
from fontTools.ttLib.tables.otTables import AlternateSubst
from fontTools.ttLib.tables.TupleVariation import TupleVariation
from fontTools.varLib.iup import iup_contour

# 2.14 coordinates in gvar and the kerning variation store.
REGULAR, BOLD = (floatToFixedToFloat(x / 600, 14) for x in (100, 400))
SUPPORTS = [(0, REGULAR, BOLD), (REGULAR, BOLD, 1), (BOLD, 1, 1)]


def contour_deltas(base, points):
    # Glyphs saves three decimal places. Fractional master coordinates in
    # this source come from untouched points in the original quadratic paths.
    deltas = [(round(u - x, 3), round(v - y, 3))
              for (x, y), (u, v) in zip(base, points, strict=True)]
    rounded = [(otRound(x), otRound(y)) for x, y in deltas]
    if deltas == rounded:
        return rounded

    def mismatches(candidate):
        inferred = iup_contour(candidate, base)
        return sum(max(abs(x - u), abs(y - v)) > .00051
                   for (x, y), (u, v) in zip(deltas, inferred))

    # An interpolated point can also land on an integer. Try omitting
    # neighboring points together when they would interrupt interpolation.
    candidate = [r if r == d else None for r, d in zip(rounded, deltas)]
    size = len(base)
    while count := mismatches(candidate):
        for length in range(1, size):
            for start in range(size):
                trial = candidate.copy()
                for j in range(start, start + length):
                    trial[j % size] = None
                if mismatches(trial) < count:
                    candidate = trial
                    break
            else:
                continue
            break
        else:
            # An edited contour may have new, genuinely fractional nodes.
            return rounded
    return candidate


def outlines(tt, layers):
    """Match each Glyphs contour to the exported start point and direction."""
    paths = [list(layer.copyDecomposedLayer().paths) if layer.components
             else list(layer.paths) for layer in layers]
    start = 0
    for end, *curves in zip(tt.endPtsOfContours, *paths, strict=True):
        base = list(tt.coordinates[start:end + 1])
        flags = [f & 1 for f in tt.flags[start:end + 1]]
        coords = []
        for path in curves:
            nodes = list(path.nodes)[::-1]
            coords.append([(n.x, n.y) for n in nodes])
            types = [int(n.type != GSOFFCURVE) for n in nodes]
            if len(coords) == 1:
                light = [(otRound(x), otRound(y)) for x, y in coords[0]]
                offset = next(i for i in range(len(light))
                              if light[i:] + light[:i] == base
                              and types[i:] + types[:i] == flags)
            if types[offset:] + types[:offset] != flags:
                raise ValueError("Incompatible quadratic contours")
        yield [contour_deltas(base, p[offset:] + p[:offset]) for p in coords[1:]]
        start = end + 1


def variations(tt, layers):
    deltas = [[], [], []]
    if tt.isComposite():
        for target, layer in zip(deltas, layers[1:]):
            for c, ref in zip(layer.components, tt.components, strict=True):
                x, y = c.position
                target.append((otRound(x) - ref.x, otRound(y) - ref.y))
    elif tt.numberOfContours:
        for contours in outlines(tt, layers):
            for target, contour in zip(deltas, contours):
                target.extend(contour)

    for values, layer, support in zip(deltas, layers[1:], SUPPORTS):
        width = otRound(layer.width) - otRound(layers[0].width)
        values.extend([(0, 0), (width, 0), (0, 0), (0, 0)])
        if any(p and p != (0, 0) for p in values):
            yield TupleVariation({"wght": support}, values)


def local_kerning(store):
    # Glyphs 4 lets the Regular region run all the way to Heavy and
    # subtracts its contribution at Bold. Restore the neighboring regions.
    regions = [r.VarRegionAxis[0] for r in store.VarRegionList.Region]
    regular, bold = ([r.PeakCoord for r in regions].index(x) for x in (REGULAR, BOLD))
    if regions[regular].EndCoord == BOLD:
        return
    if regions[regular].EndCoord != 1:
        raise ValueError("Unexpected kerning region")
    for data in store.VarData:
        if regular not in data.VarRegionIndex:
            continue
        r = data.VarRegionIndex.index(regular)
        if bold not in data.VarRegionIndex:
            data.VarRegionIndex.append(bold)
            for row in data.Item:
                row.append(0)
        b = data.VarRegionIndex.index(bold)
        for row in data.Item:
            row[b] += otRound(row[r] * (1 - BOLD) / (1 - REGULAR))
        data.calculateNumShorts()
    regions[regular].EndCoord = BOLD


def restore_alternates(font, source):
    # Glyphs 4 sorts aalt by glyph order. Retain the index of each alternate
    # as written in SUITE's explicit "sub ... from [...]" rules instead.
    rules = re.findall(r"sub\s+(\S+)\s+from\s+\[([^]]+)\]\s*;", source.features["aalt"].code)
    production = Glyphs.productionGlyphName
    order = {production(n): [production(a) for a in alts.split()] for n, alts in rules}
    table = font["GSUB"].table
    feature = next(r.Feature for r in table.FeatureList.FeatureRecord if r.FeatureTag == "aalt")
    for index in feature.LookupListIndex:
        lookup = table.LookupList.Lookup[index]
        if lookup.LookupType == 1:
            converted = []
            for single in lookup.SubTable:
                sub = AlternateSubst()
                sub.alternates = {n: [v] for n, v in single.mapping.items()}
                converted.append(sub)
            lookup.SubTable = converted
            lookup.LookupType = 3
        for sub in lookup.SubTable:
            for name, alts in sub.alternates.items():
                if name in order and set(alts) == set(order[name]):
                    sub.alternates[name] = order[name]


def build(source, raw, destination):
    if [list(m.axes) for m in source.masters] != [[300], [400], [700], [900]]:
        raise ValueError("Expected SUITE's four weight masters")
    font = TTFont(raw)
    for name in font.getGlyphOrder():
        glyph = source.glyphs[Glyphs.niceGlyphName(name)]
        layers = [glyph.layers[m.id] for m in source.masters]
        try:
            tuples = list(variations(font["glyf"][name], layers))
        except Exception as exc:
            raise ValueError(f"Cannot match exported contours for {name}") from exc
        font["gvar"].variations[name] = tuples
    local_kerning(font["GDEF"].table.VarStore)
    restore_alternates(font, source)
    # Keep the original OS/2 code-page flags, including both Korean encodings.
    font["OS/2"].ulCodePageRange1 = 0x60280001
    font.save(destination)


if __name__ == "__main__":
    build(Glyphs.font, Path(sys.argv[1]), Path(sys.argv[2]))
