"""Export the editable Suifite Hangul intermediate with the local Glyphs 4 installation."""

import argparse
import json
import os
import shutil
import subprocess
from pathlib import Path
from tempfile import TemporaryDirectory

HERE = Path(__file__).resolve().parent
SOURCE = HERE / "Suifite-Hangul.glyphs"
OUTPUT = HERE / "build" / "Suifite-Hangul.ttf"


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--verify", action="store_true", help="compare the release and check Hangul spacing")
    args = parser.parse_args()
    cli = shutil.which("glyphs") or Path.home() / ".local/bin/glyphs"
    options = ["--app", "/Applications/Glyphs 4.app"]
    python = (Path.home() / "Library/Application Support/Glyphs 4"
              / "Repositories/Python/Python.framework/Python")
    if python.exists():
        options.extend(["--python", python.resolve()])

    # The CLI imports GlyphsApp from the signed app bundle. Writing .pyc
    # files there invalidates the signature and prevents the GUI from opening.
    env = dict(os.environ, PYTHONDONTWRITEBYTECODE="1")

    with TemporaryDirectory() as temp:
        config = Path(temp) / "export.json"
        config.write_text(json.dumps({
            "sourceFiles": [{
                "filePath": str(SOURCE),
                "instances": [{"selector": {"type": "variable"}}],
            }],
        }))
        subprocess.run([cli, "export", *options, "--config", config,
                        "--format", "tt", "--output", temp], check=True, env=env)
        OUTPUT.parent.mkdir(exist_ok=True)
        subprocess.run([cli, "run", *options, HERE / "variations.py",
                        "-i", SOURCE, "--", Path(temp) / OUTPUT.name, OUTPUT], check=True, env=env)
    if args.verify:
        for script in ("verify.py", "clearance.py"):
            subprocess.run([cli, "run", *options, HERE / script, "-i", SOURCE], check=True, env=env)
    print(OUTPUT)


if __name__ == "__main__":
    main()
