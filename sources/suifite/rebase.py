"""Center Suifite's single weight axis on the existing Regular outlines."""

from functools import lru_cache

from fontTools.misc.roundTools import otRound
from fontTools.ttLib.tables.TupleVariation import TupleVariation
from fontTools.ttLib.tables._g_l_y_f import GlyphCoordinates
from fontTools.varLib.builder import buildVarRegion
from fontTools.varLib.instancer import normalize
from fontTools.varLib.iup import iup_delta, iup_delta_optimize
from fontTools.varLib.merger import MutatorMerger
from fontTools.varLib.models import supportScalar

from hangul import hangul_advance, space_hangul


SOURCE = (100, 100, 900)
TARGET = (100, 400, 900)
REGULAR = TARGET[1]
NAMED = tuple(range(100, 901, 100))


@lru_cache(None)
def samples(regions):
    """Evaluate the input as encoded in the shipped Thin-based TTF."""
    low, _, high = SOURCE
    anchors = {low, REGULAR} | {otRound(low + (high - low) * peak) for _, peak, _ in regions}
    factors = {}
    for weight in sorted(set(NAMED).union(anchors)):
        pos = {"wght": normalize(weight, SOURCE)}
        values = [supportScalar(pos, {"wght": region}) for region in regions]
        factors[weight] = [(j, f) for j, f in enumerate(values) if f]
    return tuple(sorted(anchors)), factors


@lru_cache(None)
def supports(weights):
    """Each non-default peak has a linear ramp to the next peak on either side."""
    nodes = [normalize(w, TARGET) for w in weights]
    padded = [nodes[0], *nodes, nodes[-1]]
    return {w: {"wght": tuple(padded[i:i+3])}
            for i, w in enumerate(weights) if w != REGULAR}


def rebase_deltas(anchors, points):
    base = points[REGULAR]
    peaks = supports(anchors)
    for weight, region in peaks.items():
        yield TupleVariation(region, list(points[weight] - base))

    # Retain the rounded coordinates of named instances with sparse 1-unit
    # corrections. Each correction fades out at the adjacent named or design
    # locations, so it never affects another reference outline.
    grid = supports(tuple(points))
    for weight in sorted(points.keys() - set(anchors)):
        predicted = base.copy()
        for w, region in peaks.items():
            factor = supportScalar({"wght": normalize(weight, TARGET)}, region)
            if factor:
                predicted += (points[w] - base) * factor
        predicted.toInt()
        if predicted != points[weight]:
            yield TupleVariation(grid[weight], list(points[weight] - predicted))


def compact_deltas(base, ends, variations, peak_count):
    """Share one point list across peaks, with exact TrueType IUP recovery."""
    keep = set()
    for var in variations[:peak_count]:
        sparse = iup_delta_optimize(var.coordinates, base, ends, tolerance=0)
        keep.update(i for i, delta in enumerate(sparse) if delta is not None)

    # Opposite corners of a rectangular stroke suffice. Picking the same
    # diagonal avoids storing all four when different peaks chose differently.
    start = 0
    for end in ends:
        if end == start + 3:
            keep.difference_update((start + 1, start + 3))
            keep.update((start, start + 2))
        start = end + 1

    # Check every point, including advances and the small rounding corrections.
    # Leave the whole tuple explicit if any omitted delta would change.
    for var in variations:
        sparse = [xy if i in keep else None for i, xy in enumerate(var.coordinates)]
        if iup_delta(sparse, base, ends) == var.coordinates:
            var.coordinates = sparse


def outlines(font):
    glyphs, metrics = font["glyf"], font["hmtx"].metrics
    variations = font["gvar"].variations
    # Syllables and compatibility jamo share six design locations. Store only rounding
    # corrections between these to avoid duplicating thousands of outlines.
    cmap = font.getBestCmap()
    hangul = {cmap[cp] for cp in (*range(0xAC00, 0xD7A4), *range(0x3131, 0x3164))}
    # Process the bases before resolving composite bounds and sidebearings.
    for name in sorted(font.getGlyphOrder(), key=lambda n: glyphs[n].isComposite()):
        coords, control = glyphs._getCoordinatesAndControls(name, metrics)
        tuples = variations[name]
        if not tuples:
            continue
        anchors, factors = samples(tuple(t.axes["wght"] for t in tuples))
        deltas = []
        for t in tuples:
            t.calcInferredDeltas(coords, control.endPts)
            deltas.append(GlyphCoordinates(t.coordinates))

        points = {}
        for weight, terms in factors.items():
            pos = coords.copy()
            for index, factor in terms:
                pos += deltas[index] * factor
            pos.toInt()
            # Fit spacing after rounding. Every node in a named outline
            # receives the same translation, including off-curve controls.
            if name in hangul:
                space_hangul(pos, weight, REGULAR)
            points[weight] = pos

        regular = points[REGULAR]
        glyphs._setCoordinates(name, regular, metrics)
        if name not in hangul:
            # Keep exact integer peaks for the remaining glyphs, including
            # Latin pairs whose advances combine with variable kerning.
            anchors = tuple(points)
        variations[name] = list(rebase_deltas(anchors, points))
        if control.numberOfContours > 0:
            compact_deltas(regular, control.endPts, variations[name], len(anchors) - 1)
        if name in hangul:
            # Use just the axis endpoints for widths. Extra outline masters
            # at 210, 280, 450 and 710 must not change the slope.
            for weight, region in supports(TARGET).items():
                delta = [None] * len(regular)
                delta[-3] = (hangul_advance(weight)-hangul_advance(REGULAR), 0)
                variations[name].append(TupleVariation(region, delta))


def positioning(font):
    """Apply the Regular offsets to anchors and pairs and rebuild their deltas."""
    store = font["GDEF"].table.VarStore
    old = [r.VarRegionAxis[0] for r in store.VarRegionList.Region]
    _, factors = samples(tuple((r.StartCoord, r.PeakCoord, r.EndCoord) for r in old))
    regions = [buildVarRegion(region, ["wght"]) for region in supports(tuple(factors)).values()]
    store.VarRegionList.Region = regions
    store.VarRegionList.RegionCount = len(regions)
    defaults = {}
    for outer, data in enumerate(store.VarData):
        for inner, row in enumerate(data.Item):
            deltas = dict(zip(data.VarRegionIndex, row, strict=True))
            values = {w: otRound(sum(deltas.get(i, 0)*v for i, v in terms))
                      for w, terms in factors.items()}
            base = defaults[(outer << 16) | inner] = values.pop(REGULAR)
            data.Item[inner] = [v-base for v in values.values()]
        data.VarRegionIndex = list(range(len(regions)))
        data.VarRegionCount = len(regions)
        data.calculateNumShorts(optimize=True)
    merger = MutatorMerger(font, defaults, deleteVariations=False)
    merger.mergeTables(font, [font], ["GDEF", "GPOS"])


def set_default(font):
    axis, = font["fvar"].axes
    assert axis.axisTag == "wght" and (axis.minValue, axis.defaultValue, axis.maxValue) == SOURCE
    assert not {"avar", "HVAR", "VVAR", "MVAR", "cvar"}.intersection(font.keys())
    outlines(font)
    positioning(font)
    rule, = font["GSUB"].table.FeatureVariations.FeatureVariationRecord
    condition, = rule.ConditionSet.ConditionTable
    assert condition.FilterRangeMinValue == normalize(600, SOURCE)
    condition.FilterRangeMinValue = normalize(600, TARGET)
    axis.defaultValue = REGULAR
    font["OS/2"].usWeightClass = REGULAR
