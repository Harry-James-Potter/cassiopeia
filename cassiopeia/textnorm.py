"""Text helpers for French listings.

`fold()` lowercases and strips accents while keeping the exact length of the
input, so a regex match found on the folded text maps back to the original
text (used to quote the evidence with its accents)."""
from __future__ import annotations

import re
import unicodedata

_SPECIAL = {
    "’": "'", "‘": "'", "ʼ": "'", "´": "'", "`": "'",
    " ": " ", " ": " ", " ": " ", " ": " ", "​": " ",
    "\t": " ", "\r": " ",
    "×": "x", "–": "-", "—": "-", "−": "-", "‐": "-", "‑": "-",
    "œ": "o", "Œ": "o", "æ": "a", "Æ": "a",
}
_WS = re.compile(r"\s+")


def fold(text: str) -> str:
    """'Séjour 52 m²' -> 'sejour 52 m2' (same length as the input)."""
    out = []
    for ch in text:
        rep = _SPECIAL.get(ch)
        if rep is None:
            base = "".join(c for c in unicodedata.normalize("NFKD", ch) if not unicodedata.combining(c))
            rep = base[:1] if base else " "
        out.append(rep.lower()[:1] or " ")
    return "".join(out)


def to_float(num: str) -> float:
    """'52,5' -> 52.5 ; '1 200' -> 1200.0"""
    return float(num.replace(" ", "").replace(",", "."))


def squash(text: str) -> str:
    """Collapse all whitespace (newlines included) into single spaces."""
    return _WS.sub(" ", text or "").strip()


def tidy(text: str) -> str:
    """Collapse spaces inside lines, drop empty lines, keep line breaks."""
    lines = (squash(line) for line in (text or "").splitlines())
    return "\n".join(line for line in lines if line)
