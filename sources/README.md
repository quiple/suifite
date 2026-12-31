# Editing the Hangul in Suifite

[Suifite-Hangul.glyphs](Suifite-Hangul.glyphs) is the editable source for the Korean part of Suifite. It reconstructs the outlines and variation data of [SUITE Variable 2.040](suifite/upstream/SUITE-2.040.ttf) as components. The project refines the **2,668 syllables** that had outlines in SUITE and fills in the other **8,504** to cover all **11,172 modern Hangul syllables**.

The proofs and measurements below refer to the four Hangul masters before the build fits them to Outfit. The [production guide](suifite/README.md) explains how the final scale, weight and position are set. Glyphs exports an intermediate font. The final Latin glyphs come from Outfit.

## Changes from SUITE

### Existing syllables

- In **사, 자 and 차**, the strokes that branch out from the center of ㅅ, ㅈ and ㅊ follow arcs inspired by the curved stroke of ㄱ. In heavier weights, the curves approach the thickness of a horizontal stroke as they flatten. The same principle applies to the double consonants in **쌍 and 찜** and the finals in **샀 and 값**.
- In **가, 까 and 카**, the curved strokes of the initials taper slightly toward their ends at heavier weights. At 900, the tip in **가** measures 133 units, down from 146 in SUITE and close to the 134 units in **자 and 차**. The square corners in **고, 꼬 and 코** keep their original construction.
- The upper tip of ㅎ in **하** aligns with the top of ㅏ. At 900, the stems above the crossbars in **차 and 하** each measure 111 units. In SUITE they measured 134 and 91 units respectively. At 300, the stems in **취 and 췌** extend from 84 to 120 units. In the finals ㅊ, ㅎ, ㄶ and ㅀ, lowering the crossbar lengthens the stem while keeping the top and bottom of the final in place.
- Initials were compared across syllables with the same vowel and final. At 900, the tops of the initials in **론 and 돈** both sit 797 units above the baseline. In SUITE they sat at 805 and 777 units.
- The lengths of the vowel stems and short crossbars depend on the space beside the initial. Finals are centered optically. For example, the final ㅇ in **강** moves 30 units to the right at 300 and 26 units at 400.

![SUITE and Suifite Hangul masters compared at 300, 700 and 900](../documentation/images/Comparison.png)

The [final consonant proof](../documentation/images/Finals.png) compares all 27 finals in the two designs at weights 300, 600 and 900.

### New syllables

Of the 8,504 new syllables, 6,692 take their initial and vowel together from a single SUITE syllable. The other 1,812 combine parts from different syllables, with adjustments to the width of the initial, its distance from the vowel and the space available for the final.

Where SUITE lacked the same initial and vowel with the required final layout, the reference was a vowel with a similar arrangement of stems. For example, **꼑** follows the spacing of **껙**, which also has two upright vowel strokes and a final ㄱ.

Each pair below shows the reference on the left and the new syllable on the right.

![각 and 갂, 껙 and 꼑, 떼 and 뗴, 뢸 and 뢟, and 븨 and 쁴 across all four masters](../documentation/images/Hangul.png)

All syllables have the same advance width at a given weight. These widths include the sidebearings and match SUITE at the four source masters.

| Master | Light 300 | Regular 400 | Bold 700 | Heavy 900 |
| --- | ---: | ---: | ---: | ---: |
| Advance width (1,000 UPM) | 846 | 850 | 860 | 874 |

## Editing in Glyphs

Each syllable layer contains an initial, a vowel and, where present, a final, in that order. The design uses 197 smart components and 29 regular components. The Korean labels below match the names in the Glyphs file.

- **Edit one syllable.** Select a component on the syllable layer and change its position or smart component values. Use the `자모 간격` (jamo spacing) axis to adjust the distance between the consonants of a compound final.
- **Align the top.** Use the `윗선` (top edge) axis available on 56 initial and vowel components, or adjust the height of the vowel stems. In **쵁**, for example, you can lower the top of ㅊ while keeping the ends of the curves fixed. In ㅙ, the short stem of ㅗ and the two stems of ㅐ can be adjusted independently.
- **Adjust a final.** Keep its bottom aligned and vary its top according to the initial and vowel. The `받침 높이` (final height) axis on 41 components moves both edges of a straight or curved stroke together to preserve stroke weight.
- **Edit a shared component.** Open a glyph whose name starts with `_part.`. Its notes identify the values of the `자형` (shape) axis for curved parts. Keep the point count and order compatible across the four masters and all smart layers.
- **Trace a new syllable.** Filter by the `신규 조합` (new combination) tag. The glyph notes identify the SUITE syllables that supplied each component.

## Exporting and checking the Hangul

On macOS, install Glyphs 4, glyphs-cli and the Glyphs Python runtime with fontTools. Run this command from the repository root.

```sh
python3 sources/export_hangul.py --verify
```

The [export script](export_hangul.py) uses [variations.py](variations.py) to reconstruct interpolation between the masters and TrueType interpolation of omitted point deltas (IUP). It writes `sources/build/Suifite-Hangul.ttf` and leaves the distributed fonts untouched.

The `--verify` option runs the [source comparison](verify.py) and [spacing checks](clearance.py). They compare advance widths, kerning and OpenType substitutions with SUITE and check the component structure and outlines. At intervals of 10 from 300 through 900, they inspect the upper edges of all 11,172 syllables, the spacing of the new combinations and the bottom alignment of all 27 finals. The CSV files in this directory supply reference measurements.

## Comparing Suifite with SUITE

Follow the [full build instructions](suifite/README.md#building) to update the release fonts. Open the [comparison page](../documentation/compare.html) locally to compare the final variable TTF with SUITE. Below weight 300 the page shows SUITE at its minimum weight of 300.

Run `python3 sources/proof.py` to embed both fonts in `sources/build/Suifite-Compare.html` for offline use. You can sample shared syllables, new syllables or the entire set, or enter text in the **직접 입력** field. A short line marks a syllable with no outline in SUITE.
