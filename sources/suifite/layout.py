"""Preserve the fork's layout tables and extend their existing lookups."""

from copy import deepcopy

from fontTools.otlLib.builder import (buildLookup, buildPairPosGlyphs,
                                     buildSingleSubstSubtable, buildValue)
from fontTools.ttLib.tables import otTables as ot
from fontTools.varLib.builder import buildVarData, buildVarDevTable, buildVarRegion
from fontTools.varLib.featureVars import addFeatureVariations, sortFeatureList

from hangul import FIT
from symbols import HEAVY, WON
from verify import kerning, substitutions


def append_lookup(table, lookup):
    lookups = table.LookupList
    lookups.Lookup.append(lookup)
    lookups.LookupCount = len(lookups.Lookup)
    return lookups.LookupCount-1


def substitutions_from_suite(font, suite):
    table = font["GSUB"].table
    records = table.FeatureList.FeatureRecord
    existing = {r.FeatureTag: r.Feature for r in records}
    available = set(font.getGlyphOrder())
    for tag, entries in substitutions(suite).items():
        # rvrn normally runs first. Keep width selection available on the
        # split-bar won too, including the alternate-glyph menu.
        if tag in ("fwid", "aalt"):
            narrow, full = (n+HEAVY for n in WON)
            entries[narrow] = [full] if tag == "aalt" else full
        # I.ss17 and l.ss17 are deliberately absent. The two digits in the
        # same stylistic set and their aalt entries are retained.
        if tag == "aalt":
            idx, = existing[tag].LookupListIndex
            alt = table.LookupList.Lookup[idx].SubTable[0].alternates
            for key, names in entries.items():
                if key in available:
                    for name in names:
                        if name in available and name not in alt.get(key, []):
                            alt.setdefault(key, []).append(name)
            continue
        mapping = {a: b for a, b in entries.items() if a in available and b in available}
        if tag in existing:
            idx, = existing[tag].LookupListIndex
            lookup = table.LookupList.Lookup[idx].SubTable[0].mapping
            for key, name in mapping.items():
                lookup.setdefault(key, name)
            continue
        if not mapping:
            continue
        feature = ot.Feature()
        feature.FeatureParams = None
        feature.LookupListIndex = [append_lookup(table, buildLookup([buildSingleSubstSubtable(mapping)]))]
        feature.LookupCount = 1
        record = ot.FeatureRecord()
        record.FeatureTag = tag
        record.Feature = feature
        for script in table.ScriptList.ScriptRecord:
            lang = script.Script.DefaultLangSys
            lang.FeatureIndex.append(len(records))
            lang.FeatureCount = len(lang.FeatureIndex)
        records.append(record)
    table.FeatureList.FeatureCount = len(records)
    sortFeatureList(table)


def currency(font, original):
    source = original["GSUB"].table
    rule, = source.FeatureVariations.FeatureVariationRecord
    cond, = rule.ConditionSet.ConditionTable
    lo, hi = cond.FilterRangeMinValue, cond.FilterRangeMaxValue
    assert cond.AxisIndex == 0 and (lo, hi) == (.625, 1)
    replacement, = rule.FeatureTableSubstitution.SubstitutionRecord
    assert source.FeatureList.FeatureRecord[replacement.FeatureIndex].FeatureTag == "rvrn"
    index, = replacement.Feature.LookupListIndex
    mapping = source.LookupList.Lookup[index].SubTable[0].mapping
    changes = {n: n+HEAVY for n in WON}
    for base in ("dollar", "cent"):
        name = mapping[base]
        slot = base + HEAVY
        assert slot in font["glyf"] and not original["glyf"][name].isComposite()
        font["glyf"][slot] = original["glyf"][name]
        font["hmtx"][slot] = original["hmtx"][name]
        font["gvar"].variations[slot] = original["gvar"].variations[name]
        changes[base] = slot
    # Do not enable the unrelated Dcroat substitution from the earlier release.
    addFeatureVariations(font, [([{"wght": (lo, hi)}], changes)], featureTag="rvrn")


def positioning(font, suite, original_names):
    # Preserve the Outfit variation indices. Append a separate set of regions
    # for pairs involving additional signs, following the remapped SUITE peaks.
    store = font["GDEF"].table.VarStore
    regions = store.VarRegionList
    start = len(regions.Region)
    peaks = [(w-100)/800 for w, *_ in FIT] + [1]
    for i in range(len(FIT)-1):
        regions.Region.append(buildVarRegion({"wght": tuple(peaks[i:i+3])}, ["wght"]))
    regions.RegionCount = len(regions.Region)
    deltas = []
    pairs = {}
    available = set(font.getGlyphOrder())
    for pair, values in sorted(kerning(suite)[1].items()):
        if set(pair) <= original_names or not set(pair) <= available:
            continue
        base = round(values[0])
        record = {"XAdvance": base}
        if len(set(values)) > 1:
            diff = [round(v)-base for v in (*values, values[-1])]
            if diff not in deltas:
                deltas.append(diff)
            index = (len(store.VarData) << 16) | deltas.index(diff)
            record["XAdvDevice"] = buildVarDevTable(index)
        pairs[pair] = (buildValue(record), None)
    store.VarData.append(buildVarData(range(start, regions.RegionCount), deltas))
    store.VarDataCount = len(store.VarData)
    table = font["GPOS"].table
    idx = append_lookup(table, buildLookup(buildPairPosGlyphs(pairs, font.getReverseGlyphMap(rebuild=True))))
    for feature in table.FeatureList.FeatureRecord:
        if feature.FeatureTag == "kern":
            feature.Feature.LookupListIndex.append(idx)
            feature.Feature.LookupCount += 1


def layout(font, suite, original, original_names):
    substitutions_from_suite(font, suite)
    positioning(font, suite, original_names)
    currency(font, original)
    for tag in ("GSUB", "GPOS"):
        scripts = font[tag].table.ScriptList
        hang = deepcopy(next(r for r in scripts.ScriptRecord if r.ScriptTag == "DFLT"))
        hang.ScriptTag = "hang"
        scripts.ScriptRecord.append(hang)
        scripts.ScriptRecord.sort(key=lambda r: r.ScriptTag)
        scripts.ScriptCount = len(scripts.ScriptRecord)

    # Retain the two ideographic references; provide a valid default baseline
    # for Latin and DFLT, which had an out-of-range index in the SUITE export.
    font["BASE"] = suite["BASE"]
    axis = font["BASE"].table.HorizAxis
    assert axis.BaseTagList.BaselineTag == ["idtp", "ideo"]
    axis.BaseTagList.BaselineTag.append("romn")
    axis.BaseTagList.BaseTagCount = 3
    axis.BaseScriptList.BaseScriptRecord.sort(key=lambda r: r.BaseScriptTag)
    for r in axis.BaseScriptList.BaseScriptRecord:
        values = r.BaseScript.BaseValues
        coord = ot.BaseCoord()
        coord.Format, coord.Coordinate = 1, 0
        values.BaseCoord.append(coord)
        values.BaseCoordCount = 3
        values.DefaultIndex = 1 if r.BaseScriptTag in ("hang", "hani") else 2
        values.BaseCoord[0].Coordinate = font["hhea"].ascent
        values.BaseCoord[1].Coordinate = font["hhea"].descent
