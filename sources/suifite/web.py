"""Shared CSS descriptors for the two Suifite web distributions."""


def css(weight, filename):
    return f"""@font-face {{
  font-family: "Suifite";
  src: url("./{filename}") format("woff2");
  font-style: normal;
  font-weight: {weight};
  font-display: swap;
}}
"""
