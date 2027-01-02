# Suifite

Suifite (스위핏) is a geometric sans serif for setting Hangul and Latin on the same line. It pairs the Latin letters of Outfit with a redrawn and expanded Hangul set based on SUITE. The family covers all 11,172 modern Hangul syllables and 51 Hangul compatibility jamo.

<img src="documentation/Suifite.png" width="760" alt="Suifite in nine weights from Thin to Black, showing the sentence “Snow falls over Seoul.” in Korean and English.">

## Fonts

The variable font has a single weight axis (`wght`) from 100 (Thin) to 900 (Black). The default weight is Regular (400). All nine named weights are also available as static fonts.

| Use | Variable | Static |
| --- | --- | --- |
| Desktop | [TTF](fonts/variable/Suifite[wght].ttf) | [TTF](fonts/ttf/) · [OTF](fonts/otf/) |
| Web | [WOFF2](fonts/webfonts/Suifite-Variable.woff2) · [CSS](fonts/webfonts/Suifite-Variable.css) | [WOFF2](fonts/webfonts/) · [CSS](fonts/webfonts/Suifite.css) |

To try your own text, download or clone this repository and open the [interactive specimen](documentation/specimen.html) or the [comparison with SUITE](documentation/compare.html) in a browser.

## Use Suifite on the web

### Install from npm

```sh
pnpm add suifite
```

Import the variable font once in your app entry point or root layout.

```js
import "suifite";
```

For a CSS entry point, use `@import "suifite/variable.css";` with a bundler that resolves npm packages. For the nine static weights, use `import "suifite/static.css";` instead. Both stylesheets use the same family name, so load just one.

### HTML

For a plain HTML page, add the variable font stylesheet to the document head.

```html
<link rel="stylesheet" href="https://cdn.jsdelivr.net/npm/suifite@1.0.3/fonts/webfonts/Suifite-Variable.css">
```

To self-host the fonts, copy the CSS and WOFF2 files from `fonts/webfonts/` to the same directory on your server and link to the local stylesheet.

### CSS

```css
body {
  font-family: "Suifite", system-ui, sans-serif;
  font-weight: 400;
}
```

## Design

The Hangul design grew from the 2,668 syllables in SUITE 2.040. Lee Minseo rebuilt them with reusable components in Glyphs and drew on those forms to complete the remaining 8,504 syllables. The curves of ㄱ informed the paired strokes of ㅅ, ㅈ and ㅊ.

Suifite takes its Latin letters, figures and weight axis from Fabrizio Schiavi’s fork of Outfit (version 1.104). To set the size and vertical position of the Hangul, Lee measured how syllables sit alongside capitals, lowercase letters and digits in SUITE. In Thin, the stems of H and I provide a reference for the vertical strokes in Hangul. In Black, densely packed syllables use lighter strokes to keep the spaces inside them open.

The won sign follows the shape of Outfit’s W. At weight 600 and above, the bars in ₩, $ and ¢ stop at the letterforms’ outer edges to keep their interiors clear.

## Building

The full build requires macOS, Glyphs 4, `glyphs-cli` and Python 3.11 or later. The Python environment used by Glyphs also needs fontTools. Run the following commands from the repository root.

```sh
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
./sources/build.sh --verify
```

The build exports the [Hangul source](sources/Suifite-Hangul.glyphs), combines it with the [upstream fonts](sources/suifite/upstream/), and writes the verified family to [fonts/](fonts/).

To rebuild only the static fonts from the included variable TTF, use the same Python setup and replace the last command with `./sources/build.sh --from-variable --verify`. This path works without Glyphs.

## Changelog

### 1.003 · 2027-01-02

- Balanced horizontal, vertical and curved strokes in Thin Hangul. In 월, the three bars of ㄹ now have nearly the same thickness as the horizontal stroke of ㅓ.
- Adjusted the curves of ㅇ and ㅎ and the joins in ㄱ, ㅅ, ㅈ, ㅊ and their doubled forms. The changes taper off by weight 210 for Hangul syllables. Advance widths are unchanged at every weight.

### 1.002 · 2027-01-02

Hangul syllables and compatibility jamo now gain 4 units of advance width per 100 weight units, from 815 at Thin to 847 at Black. The tighter spacing in heavier weights brings Hangul closer to the rhythm of the Latin letters. The letter shapes and Latin spacing are unchanged.

### 1.001 · 2027-01-01

- Adjusted the sidebearings of Thin and ExtraLight so Hangul syllable widths increase evenly across all nine weights.
- Aligned stroke joins in Hangul and reconnected short vowel strokes in 12 syllables and ㅝ.
- Fixed gaps in the crossbars of A, accented forms of A and Ⓐ, and in the slashed zero (`ss17`) when viewing static OTFs on macOS.

### 1.000 · 2026-12-31

First Suifite build with full modern Hangul coverage, a variable font, nine static weights and an offline type tester.

## Authors and acknowledgments

- [Lee Minseo (이민서)](https://quiple.dev) expanded and redrew the Hangul, designed additional symbols and built Suifite.
- [Sun (SUNN)](https://github.com/sun-typeface/SUITE) designed SUITE, the basis for the Hangul.
- Rodrigo Fuenzalida and [The Outfit Project Authors](https://github.com/Outfitio/Outfit-Fonts) created Outfit. [Fabrizio Schiavi](https://github.com/fabrizioschiavi/Outfit-Fonts) revised the version used here.

See [AUTHORS.txt](AUTHORS.txt) for copyright holders and [CONTRIBUTORS.txt](CONTRIBUTORS.txt) for individual credits.

## Contributing

Please [open an issue](https://github.com/quiple/Suifite/issues) or [contact Lee Minseo](mailto:quiple@quiple.dev). For a rendering issue, include the text, weight, font format and application so others can reproduce it.

## License

Suifite is available under the [SIL Open Font License, Version 1.1](OFL.txt).

## Repository layout

- [documentation/](documentation/) contains the specimens, comparison page and design proofs.
- [fonts/](fonts/) contains the variable and static fonts and web stylesheets.
- [sources/](sources/) contains the editable Glyphs project and build scripts. The [Hangul design notes](sources/README.md) and [production guide](sources/suifite/README.md) describe each stage of the build.
