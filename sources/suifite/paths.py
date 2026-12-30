"""Paths shared by the Suifite font builders and release checks."""

from pathlib import Path

HERE = Path(__file__).resolve().parent
SOURCES = HERE / "upstream"
FORK = SOURCES / "Outfit-Schiavi-1.104.ttf"
RELEASE = SOURCES / "Outfit-1.100.ttf"
HANGUL_SOURCE = HERE.parent / "build" / "Suifite-Hangul.ttf"
OUT = HERE.parents[1] / "fonts" / "variable"
TTF = OUT / "ttf" / "Suifite-Variable.ttf"
WOFF = OUT / "woff2" / "Suifite-Variable.woff2"
LICENSE = HERE.parents[1] / "LICENSE"
