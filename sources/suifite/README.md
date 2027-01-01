# Suifite production guide

[Variable TTF](../../fonts/variable/Suifite[wght].ttf) · [Variable WOFF2](../../fonts/webfonts/Suifite-Variable.woff2) · [Web CSS](../../fonts/webfonts/Suifite-Variable.css) · [Type tester](../../documentation/specimen.html) · [License](../../OFL.txt)

Suifite 1.002 combines Fabrizio Schiavi’s Outfit 1.104 with the [Hangul design based on SUITE](../README.md). Its 11,848 glyphs cover 11,785 Unicode characters, including all 11,172 modern Hangul syllables and 51 Hangul compatibility jamo. The family ships as variable TTF and WOFF2 fonts and as static TTF, OTF and WOFF2 fonts.

Open the [type tester](../../documentation/specimen.html) from a local copy of the repository to compare the same text across nine weights from 100 to 900. Use the format selector to switch between the variable WOFF2 and the three static formats.

![Mixed Hangul and Latin text, with dollar and cent forms at 599 and 600](../../documentation/images/Mixed-Type.png)

## Fitting Hangul to Outfit

Suifite follows Outfit’s `wght` range of 100–900 and defaults to Regular (400). The design reference for mixed text is the relationship between the original 2,668 Hangul syllables and the Latin letters and figures in SUITE 2.040.

At each weight, the build compares the upper and lower bounds of H, O, x and the digits 0–9 in the two fonts. The digits count as one group. Each of these four references gives an estimate of the Hangul height and vertical center in Outfit. The median of the estimates determines the scale and vertical shift. For weights below 300 the reference is SUITE 300, its lightest weight.

The proof below sets both fonts at the same size. The fine guides mark the top and bottom of H. At 400, the center of the Hangul sits 7.5 units above the center of H in both fonts.

![Size and vertical position of Hangul, capitals, lowercase letters and figures in SUITE and Suifite](../../documentation/images/Alignment.png)

The build scales the 11,172 syllables, the compatibility jamo and ㈜ uniformly in both directions. All syllables share one advance width at a given weight. The vertical shift and extra space on each side are in units per 1,000 em after scaling. A negative shift moves the outlines down.

| Suifite weight | Hangul design | Scale | Vertical shift | Initial space added per side |
| ---: | --- | ---: | ---: | ---: |
| 100 | Lighter strokes based on SUITE 300 | 95.1% | −10 | 5 |
| 210 | SUITE 300 | 94.9% | −1 | 10 |
| 280 | SUITE 400 | 94.8% | +2 | 11 |
| 450 | SUITE 700 | 94.9% | +7 | 12 |
| 710 | SUITE 900 | 94.0% | +15 | 17 |
| 900 | Heavier strokes based on SUITE 900 | 93.3% | +20 | 26 |

After rounding each outline, the build adjusts the sidebearings of all syllables and compatibility jamo uniformly. The final advance is `815 + (wght − 100) / 25` units. From Thin to Black the nine named weights use 815, 819, 823, 827, 831, 835, 839, 843 and 847 units. Where the change is an odd number of units, the right side takes one extra unit of the reduction. A stroke may extend past the advance.

The variable font interpolates advances independently of the outline masters. Two linear segments meet at Regular (400), both with the same slope. This keeps the spacing even between named weights.

The stroke measurements follow the method used for Astr. The sides and tops of ㅇ in **아, 으, 의 and 이** are compared separately with those of **O, o and 0**. At 400, the sides and tops of ㅇ average 91.1 and 80.0 units respectively. The corresponding Outfit measurements are 95.0 and 88.5 units. In the heavier weights, the round Hangul strokes are relatively lighter to leave space for the other strokes within each syllable.

Edit `FIT` in [hangul.py](hangul.py) to change the six design locations. Thin extends short ends into adjoining bars and keeps the outer edges of ㄹ aligned. Black adds weight separately to straight strokes, arcs and rings. Where extra weight would close a gap within a jamo or across the syllable, the build limits the growth of the adjacent strokes.

At Thin (100), the builder pairs the upper and lower edges of straight strokes, including the counters of ㅁ and ㅂ. It fits horizontal strokes to the 28–29 unit bars of Outfit’s E and H, and uprights to within one unit of the 32-unit stems of H and I. The checks count and measure 57,862 horizontal strokes across the 11,172 syllables.

The [curve fitter](curves.py) measures thickness perpendicular to the curve. It adjusts the counters of ㅇ and ㅎ to match the 33-unit sides and 30-unit tops of Outfit’s O, o and 0 on average. On open strokes such as ㄱ and ㅅ, it keeps the lower tip in place and preserves the angle of the end cut. The adjustments fade out at the next Hangul master (210).

At all six locations, the top bar of ㄹ begins at the left edge of the lower upright. The two arms of ㅕ and ㅖ share their start and end coordinates along the horizontal axis. They may meet the initial consonant, but their tips must stay clear of the white space on the other side of its stroke.

The [stroke fitting code](joins.py) uses the four SUITE masters to identify shared edges within each jamo. At the shoulders of ㄱ, ㄲ and ㅋ, it moves both sides of the curve and their tangent controls together to meet the bar. Short stems such as those in ㅗ and ㅜ extend into the bar to keep them connected after rounding. The variable font checks cover all six design locations and all nine named weights.

## Variable font default

The upstream Outfit file uses Thin (100) as its default. Once the two sources are combined, [rebase.py](rebase.py) makes Regular (400) the base for outlines, advances, kerning and mark positions. It also remaps the currency substitution so it still starts at 600. The six Hangul design locations stay fixed. Small rounding corrections preserve the nine static weights when the variable font is exported to integer coordinates.

To keep the `gvar` table small, the builder shares a list of points across weights. For example, two opposite corners can describe how a rectangular stroke changes. The builder omits a point’s movement only when TrueType interpolation (IUP) reconstructs it exactly. It checks every variation, including the rounding corrections.

## Characters and OpenType features

When both sources contain a character, Schiavi’s Outfit is the starting point. All Latin letters and their alternates come from Outfit. Symbols including ㎡, ㎥, ℃ and ℉ and the subscript digits use Outfit letters and superior figures.

- **Small marks.** The capitals in ℠ and ™ have extra weight and space between them at small sizes. ® keeps its superscript proportions. In ¼, ½, ¾ and %, the heavier weights leave more room beside the diagonal.
- **Enclosures.** The 105 large circled characters share the ring from Outfit’s ©. At any given weight their outer and inner circles coincide. The 26 reversed letters share the same outer circle. All advance by 1,000 units.
- **Circled numbers.** Single and double digits have separate weight adjustments. In ⑩–⑮, the two digits are 46–54 units apart depending on their shapes and weight. The parallel stems in ⑪ need 64–68 units.
- **Other symbols.** The warning sign ⚠ places Outfit’s exclamation mark inside a triangle with rounded corners. The [symbol builder](symbols.py) generates Black outlines for brackets, arrows and geometric shapes from SUITE. It limits the weight gain where gaps are narrow, as in double corner brackets.

Suifite retains Outfit’s `aalt`, `ccmp`, `dlig`, `frac`, `liga`, `ordn`, `pnum`, `salt`, `ss01`, `sups`, `tnum`, `kern`, `mark` and `mkmk` features. Where the same feature exists in both sources, Outfit’s existing mappings take precedence.

SUITE contributes fullwidth won substitution (`fwid`), inferior figures (`sinf` and `subs`), alternate 0 and 1 (`ss17`), alternate arrows (`ss18`), proportional and tabular periods and commas, and kerning for additional symbols. The alternate and inferior digits use Outfit’s figures. The `ss17` alternates for I and l are excluded.

### Currency

The won sign uses Outfit’s W, the crossbar position of H and the stem weight of the dollar sign. ₩ (U+20A9) is proportional. ￦ (U+FFE6) has an advance of 1,000 units at every weight. Enabling `fwid` substitutes the fullwidth form.

The `rvrn` feature restores the alternate dollar and cent outlines and the switching weight from [Outfit 1.100](upstream/README.md). At 600 and above, the interior vertical bars in the dollar and cent signs and the interior horizontal bars in both won signs disappear. Đ keeps Schiavi’s design. Variable fonts use OpenType feature variations for the switch. Each static font includes the appropriate form as its default glyph.

![Enclosures, currency signs, units and superscripts by weight](../../documentation/images/Symbols.png)

![Trademark and copyright signs, circled numbers, fractions and percentages](../../documentation/images/Marks.png)

### Circled Hangul and music notes

The [Hangul specimen](../../documentation/specimen.html#korean) shows all 31 characters from ㉠ through ㉾ ([U+3260–U+327E](https://www.unicode.org/charts/PDF/U3200.pdf)). They include the consonants, syllables from 가 to 하, ㉼ (참고), ㉽ (주의) and ㉾ (우). Each uses Suifite’s own forms, resized and positioned inside the ring. The more crowded ㄹ, ㅌ and two-syllable signs have separate weight adjustments.

The [nine-weight proof](../../documentation/images/Circled-Hangul-Weights.png) shows ㉮–㉻, ㉼ and ㉽. In ㉮–㉻ and ㉽, the horizontal centering at Light (300) serves as the reference for all weights. In heavy ㉼ and ㉽ the inner strokes stay lighter than the ring to keep the counters of ㅁ and ㅇ open.

The notes ♩, ♪, ♫ and ♬ retain SUITE’s angled noteheads and open counters. The stems follow the upright of Outfit’s H. One beam connects ♫ and two connect ♬.

![Circled Hangul and four music notes across the weight range](../../documentation/images/Circled-Hangul.png)

### Circled Latin letters

The [alphabet specimen](../../documentation/specimen.html#alphabet) covers uppercase Ⓐ–Ⓩ, lowercase ⓐ–ⓩ, reversed 🅐–🅩, italic 🄫 and 🄬, and the sound recording copyright sign ℗. Use the alphabet button to load the entire set into the text field.

℗ (U+2117) and Ⓟ (U+24C5) share a design, as do © (U+00A9) and Ⓒ (U+24B8). Each retains its own code point. ® is superscript-sized, while Ⓡ uses the full-size ring. The [enclosure builder](enclosed.py) adjusts the proportions and position of each letter individually. Ⓘ and 🅘 have horizontal bars to distinguish them from lowercase ⓛ.

![Circled Latin letters, reversed letters, copyright and registered signs](../../documentation/images/Circled-Latin.png)

## Building

Edit the components in [Suifite-Hangul.glyphs](../Suifite-Hangul.glyphs). Both Outfit versions and the reference SUITE font are [pinned locally](upstream/README.md). Run these commands from the repository root with Python 3.11 or later.

```sh
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
```

### Full build

The full build requires macOS, Glyphs 4, glyphs-cli and a Glyphs Python environment with fontTools.

```sh
./sources/build.sh --verify
```

1. The [Glyphs exporter](../export_hangul.py) writes `sources/build/Suifite-Hangul.ttf`. This is an intermediate file.
2. The [variable builder](build.py) maps the Hangul masters onto Outfit’s weight axis and combines the two sources. It writes the variable TTF to `fonts/variable/` and the WOFF2 and CSS to `fonts/webfonts/`.
3. The [static builder](static.py) pins the nine named weights. Each TTF supplies the corresponding WOFF2 and a CFF OTF with cubic Bézier curves. The output directories are `fonts/ttf/`, `fonts/otf/` and `fonts/webfonts/`.
4. The `--verify` option checks the Hangul source and spacing, then runs the [variable](check.py) and [static](check_static.py) tests. The variable checks compare height and vertical center at 81 locations and verify every syllable’s advance at all 801 integer weights. They shape all 11,172 syllables at 12 weights and check the currency switch between 599 and 600. The static checks cover glyphs, advances, naming, layout and the entire Hangul set at every named weight.

### Static fonts only

This command uses the variable TTF in the repository and works without Glyphs.

```sh
./sources/build.sh --from-variable --verify
```

### Release archive

```sh
python sources/suifite/package.py
```

The archive at `sources/build/Suifite-1.002.zip` contains 29 fonts, two stylesheets, the license and an offline specimen. Extract the archive and open `Suifite.html`. See the [project README](../../README.md) for installation and web use.

## Credits and distribution

Rodrigo Fuenzalida and The Outfit Project Authors created Outfit. Fabrizio Schiavi revised it. Sun (SUNN) designed SUITE. [Lee Minseo](https://quiple.dev) expanded and adapted the Hangul and combined the two families. Contact [quiple@quiple.dev](mailto:quiple@quiple.dev).

Include the [copyright notices and SIL Open Font License 1.1](../../OFL.txt) when distributing Suifite. The original SUITE license reserves the name SUITE.
