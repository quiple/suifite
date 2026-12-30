# Suifite · 스위핏

스위핏은 한글과 로마자를 함께 쓰기 위해 만든 글꼴입니다. Fabrizio Schiavi가 수정한 Outfit 1.104에 SUITE 2.040을 바탕으로 다듬은 한글을 결합했습니다. 한글 완성자 11,172자와 호환 자모 51자를 지원합니다.

**1.000** · [가변 TTF](fonts/variable/ttf/Suifite-Variable.ttf) · [가변 WOFF2](fonts/variable/woff2/Suifite-Variable.woff2) · [직접 입력 견본](sources/suifite/specimen.html) · [원본 SUITE와 비교](sources/compare.html)

![한글과 로마자의 굵기별 조판, 599와 600에서 달라지는 달러와 센트](sources/suifite/Suifite.png)

## 글꼴 선택

- **가변 글꼴**은 파일 하나로 100부터 900까지 굵기를 연속해서 조절합니다. 본문에 쓰는 Regular는 400, Bold는 700입니다.
- **정적 글꼴**은 아래 표에서 필요한 굵기만 선택할 수 있습니다. 데스크톱에서는 TTF 또는 OTF를, 웹에서는 WOFF2를 사용하세요. 같은 이름의 글꼴이 중복 표시되지 않도록 한 가지 형식만 설치하는 것을 권합니다.
- **원·달러·센트**는 600부터 내부 획을 생략합니다. `₩`은 비례폭이고 `￦`은 전각입니다. 가변 글꼴의 자동 전환을 지원하지 않는 앱에서는 정적 글꼴에 해당 모양이 들어 있습니다.

| 굵기 | 스타일 | TTF | OTF | WOFF2 |
| ---: | --- | --- | --- | --- |
| 100 | Thin | [TTF](fonts/static/ttf/Suifite-Thin.ttf) | [OTF](fonts/static/otf/Suifite-Thin.otf) | [WOFF2](fonts/static/woff2/Suifite-Thin.woff2) |
| 200 | ExtraLight | [TTF](fonts/static/ttf/Suifite-ExtraLight.ttf) | [OTF](fonts/static/otf/Suifite-ExtraLight.otf) | [WOFF2](fonts/static/woff2/Suifite-ExtraLight.woff2) |
| 300 | Light | [TTF](fonts/static/ttf/Suifite-Light.ttf) | [OTF](fonts/static/otf/Suifite-Light.otf) | [WOFF2](fonts/static/woff2/Suifite-Light.woff2) |
| 400 | Regular | [TTF](fonts/static/ttf/Suifite-Regular.ttf) | [OTF](fonts/static/otf/Suifite-Regular.otf) | [WOFF2](fonts/static/woff2/Suifite-Regular.woff2) |
| 500 | Medium | [TTF](fonts/static/ttf/Suifite-Medium.ttf) | [OTF](fonts/static/otf/Suifite-Medium.otf) | [WOFF2](fonts/static/woff2/Suifite-Medium.woff2) |
| 600 | SemiBold | [TTF](fonts/static/ttf/Suifite-SemiBold.ttf) | [OTF](fonts/static/otf/Suifite-SemiBold.otf) | [WOFF2](fonts/static/woff2/Suifite-SemiBold.woff2) |
| 700 | Bold | [TTF](fonts/static/ttf/Suifite-Bold.ttf) | [OTF](fonts/static/otf/Suifite-Bold.otf) | [WOFF2](fonts/static/woff2/Suifite-Bold.woff2) |
| 800 | ExtraBold | [TTF](fonts/static/ttf/Suifite-ExtraBold.ttf) | [OTF](fonts/static/otf/Suifite-ExtraBold.otf) | [WOFF2](fonts/static/woff2/Suifite-ExtraBold.woff2) |
| 900 | Black | [TTF](fonts/static/ttf/Suifite-Black.ttf) | [OTF](fonts/static/otf/Suifite-Black.otf) | [WOFF2](fonts/static/woff2/Suifite-Black.woff2) |

## 웹에서 사용하기

[가변 CSS](fonts/variable/woff2/Suifite-Variable.css)와 WOFF2를 같은 폴더에 두고 아래와 같이 불러옵니다. 정적 글꼴을 쓸 때는 [정적 CSS](fonts/static/woff2/Suifite.css)와 아홉 개의 정적 WOFF2를 함께 두고 링크 경로만 바꾸면 됩니다.

```html
<link rel="stylesheet" href="./fonts/variable/woff2/Suifite-Variable.css">
<style>
  body { font-family: "Suifite", sans-serif; font-weight: 400; }
  strong { font-weight: 700; }
</style>
```

## 견본과 제작 자료

저장소를 내려받고 [견본](sources/suifite/specimen.html)을 브라우저에서 열면 입력한 문장을 가변·정적 글꼴로 비교할 수 있습니다. [한글 비교표](sources/compare.html)에서는 SUITE에 있던 2,668자와 추가한 8,504자를 나누어 볼 수 있습니다.

- [한글 편집 원본](sources/Suifite-Hangul.glyphs)과 [컴포넌트 편집 방법](sources/README.md)
- [원본 SUITE와 스위핏의 한영 조판 비교](sources/suifite/Alignment.png)
- [원문자와 단위 기호, 599와 600의 통화 기호 비교](sources/suifite/Symbols.png)
- [한글 원문자 31자와 음표의 굵기별 견본](sources/suifite/Circled-Hangul.png) · [직접 굵기 조절](sources/suifite/specimen.html#korean)
- [알파벳 원문자와 ℗·©·®의 굵기별 견본](sources/suifite/Circled-Latin.png) · [직접 굵기 조절](sources/suifite/specimen.html#alphabet)
- [℠·™·®·©와 원문자, 분수의 굵기별 견본](sources/suifite/Marks.png)
- [굵기 대응표, OpenType 기능, 빌드와 검사](sources/suifite/README.md)
- [원본 자료와 사용한 리비전](sources/suifite/upstream/README.md)

## 제작과 라이선스

Outfit은 Rodrigo Fuenzalida와 The Outfit Project Authors가 제작하고 Fabrizio Schiavi가 수정했습니다. SUITE는 Sun(SUNN)이 제작했습니다. 스위핏의 한글 확장과 자형 조정, 두 글꼴의 결합은 [이민서(Lee Minseo)](https://quiple.dev)가 작업했습니다.

스위핏은 [SIL Open Font License 1.1](LICENSE)로 배포합니다. 배포용 폴더에도 [저작권 고지와 라이선스](fonts/Suifite-OFL.txt)를 포함했습니다. 문의는 [quiple@quiple.dev](mailto:quiple@quiple.dev)로 보내 주세요.
