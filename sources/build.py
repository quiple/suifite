"""Build the complete Suifite family. Run from any working directory."""

from argparse import ArgumentParser
from pathlib import Path
import subprocess
import sys

HERE = Path(__file__).resolve().parent


def run(script, *args):
    subprocess.run([sys.executable, HERE / script, *args], check=True)


def main():
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("--verify", action="store_true", help="verify sources and generated fonts")
    parser.add_argument("--from-variable", action="store_true",
                        help="use the checked-in Suifite TTF to rebuild static fonts without Glyphs")
    args = parser.parse_args()
    if not args.from_variable:
        run("export_hangul.py", *(["--verify"] if args.verify else []))
        run("suifite/build.py")
        if args.verify:
            run("suifite/check.py")
    run("suifite/static.py")
    if args.verify:
        run("suifite/check_static.py")


if __name__ == "__main__":
    main()
