"""Paths shared by the Suifite font builders and release checks."""

from pathlib import Path

HERE = Path(__file__).resolve().parent
SOURCES = HERE / "upstream"
FORK = SOURCES / "Outfit-Schiavi-1.104.ttf"
RELEASE = SOURCES / "Outfit-1.100.ttf"
HANGUL_SOURCE = HERE.parent / "build" / "Suifite-Hangul.ttf"
ROOT = HERE.parents[1]
FONTS = ROOT / "fonts"
WEB = FONTS / "webfonts"
TTF = FONTS / "variable" / "Suifite[wght].ttf"
WOFF = WEB / "Suifite-Variable.woff2"
LICENSE = ROOT / "OFL.txt"
