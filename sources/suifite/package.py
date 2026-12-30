"""Bundle only Suifite release files, the license and an offline type tester."""

from zipfile import ZIP_DEFLATED, ZipFile, ZipInfo

from fontTools.ttLib import TTFont

from paths import HERE, OUT, TTF, WOFF
from static import FORMATS, STATIC, path_for, styles


def main():
    with TTFont(TTF) as font:
        version = font["name"].getDebugName(5).removeprefix("Version ")
    family = f"Suifite-{version}"
    target = HERE.parent / "build" / f"{family}.zip"
    target.parent.mkdir(parents=True, exist_ok=True)
    files = [TTF, WOFF, WOFF.with_suffix(".css"), STATIC / "woff2/Suifite.css",
             OUT.parent / "Suifite-OFL.txt"]
    files.extend(path_for(style, ext) for _, style in styles() for ext in FORMATS)
    specimen = (HERE / "specimen.html").read_text(encoding="utf-8")
    with ZipFile(target, "w") as bundle:
        for path in files:
            name = path.relative_to(OUT.parent.parent).as_posix()
            bundle.writestr(ZipInfo(f"{family}/{name}"), path.read_bytes(), ZIP_DEFLATED)
        bundle.writestr(ZipInfo(f"{family}/Suifite.html"),
                        specimen.replace("../../fonts/", "fonts/"), ZIP_DEFLATED)
    print(target)


if __name__ == "__main__":
    main()
