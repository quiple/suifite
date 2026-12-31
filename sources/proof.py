"""Make an offline release comparison or inspect two complete Suifite builds."""

from argparse import ArgumentParser
from base64 import b64encode
from pathlib import Path

HERE = Path(__file__).resolve().parent
BUILD = HERE / "build"
HANGUL = range(0xAC00, 0xD7A4)


def glyph(font, name):
    points, controls = font["glyf"]._getCoordinatesAndControls(name, font["hmtx"].metrics)
    regions = []
    for region in font["gvar"].variations[name]:
        region.calcInferredDeltas(points, controls.endPts)
        regions.append((region.axes, region.coordinates))
    return points, controls.endPts, controls.flags, regions


def changes(before, after):
    from fontTools.ttLib import TTFont

    with TTFont(before) as old, TTFont(after) as new:
        left, right = old.getBestCmap(), new.getBestCmap()
        for font, cmap in [(old, left), (new, right)]:
            for cp in HANGUL:
                if not font["glyf"][cmap[cp]].numberOfContours:
                    raise ValueError(f"{chr(cp)} has no contours in {font.reader.file.name}")
        return "".join(chr(cp) for cp in HANGUL
                       if glyph(old, left[cp]) != glyph(new, right[cp]))


PAGE = """<!doctype html>
<html lang="ko"><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>Suifite 한글 교정표</title>
<style>
@font-face{font-family:Before;src:url(data:font/ttf;base64,@OLD@);font-weight:100 900}
@font-face{font-family:After;src:url(data:font/ttf;base64,@NEW@);font-weight:100 900}
*{box-sizing:border-box}
body{margin:0;background:#fbfaf7;color:#182d30;font:15px -apple-system,BlinkMacSystemFont,sans-serif}
header{background:#fbfaf7;position:sticky;top:0;padding:15px 3vw;border-bottom:1px solid #ccd6cf;z-index:2}
h1{font-size:19px;letter-spacing:-.04em;margin:0 0 12px}
small{font-weight:400;color:#47665e;font-size:13px;margin-left:10px}
nav,label{display:flex;align-items:center;gap:8px;flex-wrap:wrap}
nav{gap:12px}
input,select,button{accent-color:#116a5d;background:white;color:inherit;border:1px solid #cbd3cb;
border-radius:6px;padding:5px;font:inherit}
input[type=text]{width:7em}
input[type=range]{width:9em}
output{font-variant-numeric:tabular-nums;min-width:2em}
button{cursor:pointer}
main{padding:0 3vw 40px;overflow-x:auto}
section{width:max-content;min-width:100%;padding:18px 0 14px;border-bottom:1px solid #ccd6cf}
h2{font-size:15px;margin:0 0 10px;color:#34645a}
.row{display:grid;align-items:center;grid-template-columns:60px repeat(28,var(--size));width:max-content}
.row span{font-size:12px;color:#57716b;text-align:center}
.row b{font-weight:400;font-size:12px}
i{font:var(--w) var(--size)/1.23 After;text-align:center;font-synthesis:none}
.old i{font-family:Before;color:#545b5a}
.new i{color:#085e53}
.mark .new i.edit{background:#e1f3ed}
i.hit{outline:2px solid #ba632d;outline-offset:-1px}
.hide .old{display:none}
</style>
<header><h1>Suifite 한글 교정표 <small>399묶음 · 11,172자 · @COUNT@자 수정</small></h1>
<nav>
<label>초성 <select id="lead"></select></label>
<label>중성 <select id="vowel"></select></label>
<label><input id="search" type="text" aria-label="한 글자 찾기" placeholder="한 글자 찾기" maxlength="1"></label>
<label>굵기 <input id="weight" type="range" min="100" max="900" value="300"><output id="w"></output></label>
<label>크기 <input id="size" type="range" min="24" max="124" value="42"><output id="px"></output></label>
<label><input type="checkbox" id="both" checked>수정 전</label>
<label><input type="checkbox" id="mark" checked>수정 표시</label>
<button id="prev">이전</button><button id="next">다음</button><button id="reset">전체</button>
</nav></header>
<main id="page"></main>
<script>
const by=id=>document.getElementById(id), lead=by("lead"), vowel=by("vowel"), page=by("page")
const changed=new Set("@CHANGED@"), initials="ㄱㄲㄴㄷㄸㄹㅁㅂㅃㅅㅆㅇㅈㅉㅊㅋㅌㅍㅎ", vowels="ㅏㅐㅑㅒㅓㅔㅕㅖㅗㅘㅙㅚㅛㅜㅝㅞㅟㅠㅡㅢㅣ"
const ends="–ㄱㄲㄳㄴㄵㄶㄷㄹㄺㄻㄼㄽㄾㄿㅀㅁㅂㅄㅅㅆㅇㅈㅊㅋㅌㅍㅎ"
for(const [select,letters] of [[lead,initials],[vowel,vowels]]){
  select.add(new Option("전체","-1"))
  Array.from(letters).forEach((ch,i)=>select.add(new Option(ch,i)))
  select.onchange=()=>{by("search").value="";draw()}
}
function controls(){
  const size=by("size").value+"px", weight=by("weight").value
  by("px").textContent=size
  by("w").textContent=weight
  page.style.setProperty("--size",size)
  page.style.setProperty("--w",weight)
  page.classList.toggle("hide",!by("both").checked)
  page.classList.toggle("mark",by("mark").checked)
}
function draw(hit=""){
  const rows=[]
  for(let g=0;g<399;g++){
    const l=Math.floor(g/21),v=g%21
    if((lead.value>=0 && +lead.value!==l)||(vowel.value>=0 && +vowel.value!==v))continue
    const chars=Array.from(ends,(_,t)=>String.fromCharCode(44032+28*g+t))
    const cells=chars.map(ch=>'<i title="'+ch+' U+'+ch.charCodeAt(0).toString(16).toUpperCase()+'" class="'+
      (ch===hit?"hit ":"")+(changed.has(ch)?"edit":"")+'">'+ch+'</i>').join("")
    rows.push('<section><h2>'+chars[0]+'　'+initials[l]+' + '+vowels[v]+'<small>'+ (g+1)+' / 399</small></h2>'+
      '<div class="row"><b>받침</b>'+Array.from(ends,ch=>'<span>'+ch+'</span>').join("")+'</div>'+
      '<div class="row old"><b>수정 전</b>'+cells+'</div><div class="row new"><b>수정 후</b>'+cells+'</div></section>')
  }
  page.innerHTML=rows.join("")
  window.scrollTo(0,0)
  page.scrollLeft=0
  if(hit)page.querySelector(".new .hit").scrollIntoView({block:"nearest",inline:"center"})
}
function jump(g,hit=""){
  lead.value=Math.floor(g/21)
  vowel.value=g%21
  by("search").value=hit
  draw(hit)
}
function search(e){
  if(e.isComposing)return
  const s=by("search").value
  if(/^[가-힣]$/.test(s))jump(Math.floor((s.charCodeAt(0)-44032)/28),s)
}
by("search").oninput=search
by("search").oncompositionend=search
by("search").onfocus=e=>e.target.select()
for(const id of ["size","weight","both","mark"])by(id).oninput=controls
for(const [id,step] of [["prev",-1],["next",1]])by(id).onclick=()=>{
  const g=Math.max(0,+lead.value)*21+Math.max(0,+vowel.value)
  jump((g+step+399)%399)
}
by("reset").onclick=()=>{lead.value=vowel.value="-1";by("search").value="";draw()}
controls()
const first="켹"
jump(Math.floor((first.charCodeAt(0)-44032)/28),first)
</script></html>"""


def release_page(after):
    """Bundle the same page and both variable fonts for use over file://."""
    html = (HERE.parent / "documentation/compare.html").read_text(encoding="utf-8")
    for url, path in [
        ("../sources/suifite/upstream/SUITE-2.040.ttf", HERE / "suifite/upstream/SUITE-2.040.ttf"),
        ("../fonts/variable/Suifite[wght].ttf", after),
    ]:
        if html.count(f'url("{url}")') != 1:
            raise ValueError(f"Expected one font URL for {url}")
        data = b64encode(path.read_bytes()).decode("ascii")
        html = html.replace(f'url("{url}")', f'url("data:font/ttf;base64,{data}")')
    return html


def main():
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("before", nargs="?", type=Path,
                        help="compare two complete builds by initial and vowel instead")
    parser.add_argument("--after", type=Path, default=HERE.parent / "fonts/variable/Suifite[wght].ttf")
    parser.add_argument("--out", type=Path)
    args = parser.parse_args()
    if not args.before:
        out = args.out or BUILD / "Suifite-Compare.html"
        out.parent.mkdir(exist_ok=True, parents=True)
        out.write_text(release_page(args.after), encoding="utf-8")
        print(out)
        return
    args.out = args.out or BUILD / "Suifite-Hangul.html"
    args.out.parent.mkdir(exist_ok=True, parents=True)
    edited = changes(args.before, args.after)
    html = PAGE.replace("@CHANGED@", edited).replace("@COUNT@", f"{len(edited):,}")
    for token, font in (("@OLD@", args.before), ("@NEW@", args.after)):
        html = html.replace(token, b64encode(font.read_bytes()).decode("ascii"))
    args.out.write_text(html, encoding="utf-8")
    print(f"{args.out} ({len(edited)} changed)")


if __name__ == "__main__":
    main()
