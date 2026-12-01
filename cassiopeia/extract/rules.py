"""Find room sizes, dimensions and ceiling heights in French listing text.

`facts()` gives the largest room or space to convert. Matching uses it to check
requirements about a room's size when Claude isn't available (see matching.py).
`analyze()` is the older table tennis score, kept for its tests and the
`ping-pong` mention flag.

Pure Python and offline, so it runs on every listing, even on the few lines of
an alert email."""
from __future__ import annotations

import re
from dataclasses import dataclass

from ..textnorm import fold, squash, to_float

# Usable as they are.
ROOM_LABELS = (
    "double sejour", "salle de sejour", "sejour", "salon", "salle a manger",
    "pieces de vie", "piece de vie", "pieces a vivre", "piece a vivre",
    "espace de vie", "espace a vivre", "living room", "living",
    "salle de jeux", "salle de jeu", "salle de reception", "salle de sport",
    "salle de fitness", "salle de cinema", "salle de musique", "salle de danse",
    "salle de billard", "salle polyvalente", "salle des fetes", "salle de classe",
    "grande salle", "salle", "salles", "piece", "pieces", "veranda", "mezzanine",
    "loft", "bureau", "suite parentale", "chambre", "chambres", "pool house",
)
# Would need work, or may be too low or sloped.
CONVERTIBLE_LABELS = (
    "sous-sol", "soubassement", "garage double", "double garage", "garage triple",
    "triple garage", "garages", "garage", "ateliers", "atelier", "granges", "grange",
    "hangars", "hangar", "dependances", "dependance", "annexe", "remise",
    "local commercial", "local professionnel", "local d'activite", "local", "locaux",
    "entrepot", "chai", "ecuries", "ecurie", "etable", "bergerie", "grenier",
    "combles", "comble", "caves", "cave", "preau", "batiment", "plateau", "boutique",
)


def _key(label: str) -> str:
    return re.sub(r"[\s-]+", " ", label.strip())


KIND = {_key(label): "room" for label in ROOM_LABELS}
KIND.update({_key(label): "convertible" for label in CONVERTIBLE_LABELS})

BARN_LIKE = {
    "garage double", "double garage", "garage triple", "triple garage", "garages", "garage",
    "ateliers", "atelier", "granges", "grange", "hangars", "hangar", "dependances", "dependance",
    "annexe", "remise", "local commercial", "local professionnel", "local d'activite", "local",
    "locaux", "entrepot", "chai", "ecuries", "ecurie", "etable", "bergerie", "preau", "batiment",
    "plateau", "boutique",
}
UNDERGROUND = {"sous sol", "soubassement", "caves", "cave"}
SLOPED = {"grenier", "combles", "comble"}
COUNT_LABELS = {"piece", "pieces", "salle", "salles", "chambre", "chambres"}  # "5 pièces 120 m²"
BIG_OK = {
    "loft", "plateau", "hangar", "hangars", "grange", "granges", "entrepot", "batiment", "local",
    "locaux", "local commercial", "local professionnel", "local d'activite", "dependance",
    "dependances", "sous sol", "ecurie", "ecuries", "etable", "bergerie", "atelier", "ateliers",
    "garages", "chai", "salle polyvalente", "salle des fetes", "preau", "remise", "annexe", "boutique",
}
MIN_M2, ROOM_MAX_M2, BIG_MAX_M2 = 8, 400, 2000


def _pattern(label: str) -> str:
    return r"[\s-]+".join(re.escape(word) for word in re.split(r"[\s-]+", label))


_ALT = "|".join(_pattern(lbl) for lbl in sorted({*ROOM_LABELS, *CONVERTIBLE_LABELS}, key=len, reverse=True))
_LABEL = re.compile(rf"(?<![a-z])(?:{_ALT})(?![a-z])")
_NUM = r"(?P<num>\d{1,3}(?: \d{3})?(?:[.,]\d{1,2})?)"
_M2 = r"\s?(?:m2|m 2|metres? carres?)(?![a-z0-9])"
_ADJ = (r"(?:tres\s+)?(?:beau|bel|belle|beaux|grand|grande|vaste|superbe|magnifique|lumineux|"
        r"lumineuse|joli|jolie|spacieux|spacieuse|immense|agreable)")
# "séjour lumineux de 52 m²"
_LABEL_FIRST = re.compile(rf"(?<![a-z])(?P<label>{_ALT})(?![a-z])(?P<gap>[^\d.;!?\n,]{{0,45}}?){_NUM}{_M2}")
# "52 m² de pièce de vie"
_NUM_FIRST = re.compile(
    rf"(?<![\d.,])(?<!\d ){_NUM}{_M2}\s*(?:environ\s+)?(?:de|d')\s*(?:{_ADJ}\s+)?(?P<label>{_ALT})(?![a-z])"
)
# Words that mean the number is about the whole property, not the room.
_GAP_BLOCK = re.compile(
    r"(?<![a-z])(?:maison|habitables?|habitation|terrain|parcelle|jardin|propriete|ensemble|le tout|"
    r"au total|appartement|logement|batisse|longere|villa|pavillon|demeure|immeuble|eau|lot|sur)(?![a-z])"
)
_COUNT_BEFORE = re.compile(r"(?:\d|(?<![a-z])(?:deux|trois|quatre|cinq|six|sept|huit|neuf|dix|onze|douze))\s*$")
_D = r"\d{1,2}(?:[.,]\d{1,2})?"
# "10 x 5,5 m", "10 m sur 5 m"
_DIMS = re.compile(
    rf"(?<![\d.,])(?P<a>{_D})\s?(?:m|metres?)?\s?(?:x|\*|sur)\s?(?P<b>{_D})\s?(?:m(?![a-z0-9])|metres?(?![a-z]))?(?!\d)"
)

_H = r"(?P<h>\d(?:[.,]\d{1,2})?)"
_UNIT = r"\s?(?:m(?![a-z0-9])|metres?(?![a-z]))"
_CEIL = (
    re.compile(
        rf"(?:hauteur\s+(?:sous|de)\s+(?:plafond|plafonds|poutres?|faitage|charpente)|(?<![a-z])hsp(?![a-z]))"
        rf"\s*(?:de|d'environ|d'env|environ|:|=|a|superieure\s+a|>)?\s*(?:plus\s+de\s+)?{_H}{_UNIT}"
    ),
    re.compile(
        rf"(?<![\d.,]){_H}{_UNIT}\s*(?:de\s+)?(?:hauteur\s+sous\s+(?:plafond|poutres?|faitage)|"
        rf"sous\s+plafond|sous\s+poutres?|(?<![a-z])hsp(?![a-z]))"
    ),
    re.compile(rf"plafonds?\s+(?:a|de|d'environ|culminant\s+a)\s*{_H}{_UNIT}"),
    re.compile(
        rf"(?:volume|volumes|plafond|plafonds|piece|salle|sejour|grange|hangar|atelier|garage|sous[\s-]sol|loft)"
        rf"[^.\n,;]{{0,30}}?(?<![\d.,]){_H}{_UNIT}\s+(?:de\s+)?(?:hauteur|haut)(?![a-z])"
    ),
)

_FLAGS = {name: re.compile(pattern) for name, pattern in {
    "table tennis mention": r"ping[\s-]?pong|tennis de table|table de ping",
    "games room": r"salle de jeux?(?![a-z])|billard|salle de sport|salle de fitness",
    "high ceiling": (r"cathedrale|double hauteur|grande hauteur|belle hauteur|hauts? plafonds?|"
                     r"plafonds? hauts?(?![a-z])|tres haut de plafond|beaux volumes|grands volumes|"
                     r"volumes? genereux|volume exceptionnel|charpente apparente"),
    "low ceiling": (r"mansarde|sous[\s-]pentes?|sous les toits|bas(?:se)? de plafond|plafonds? bas(?![a-z])|"
                    r"hauteur (?:limitee|reduite)"),
    "semi-buried": r"semi[\s-]enterre",
    "full basement": r"sous[\s-]sol (?:complet|total|totale|integral|enterre)",
    "big garage": (r"garages? (?:double|triple)|(?:double|triple) garage|"
                   r"garage (?:pour )?(?:deux|2|trois|3) (?:voitures|vehicules)"),
    "outbuilding": (r"(?<![a-z])(?:grange|granges|hangar|hangars|dependances?)(?![a-z])|corps de ferme|longere|"
                    r"batiment agricole|ancien(?:ne)? (?:atelier|ecurie|etable|bergerie|commerce|boutique|ecole|chai)"),
    "workshop or loft": r"(?<![a-z])(?:atelier|ateliers|loft|plateau)(?![a-z])|local (?:commercial|professionnel|d'activite)",
    "open kitchen": r"cuisine (?:ouverte|americaine|us(?![a-z]))|ouverte? sur (?:la |une )?cuisine",
    "l-shaped": r"(?<![a-z])en l(?![a-z'])|en forme de l(?![a-z])|en equerre",
    "pillars": r"(?<![a-z])(?:poteaux?|piliers?)(?![a-z])",
}.items()}
HINT_FLAGS = {"full basement", "big garage", "outbuilding", "workshop or loft", "high ceiling", "games room"}


@dataclass
class Space:
    key: str        # normalised label, e.g. "sous sol"
    label: str      # as written in the listing, e.g. "sous-sol"
    m2: float
    kind: str       # "room" or "convertible"
    start: int
    end: int
    dims: tuple[float, float] | None = None


def _prepare(text: str) -> tuple[str, str]:
    raw = text or ""
    low = fold(raw)
    # "d'env. 55 m²": keep the length, drop the abbreviation dot.
    low = re.sub(r"(?<![a-z])(env|approx)\.", lambda m: m.group(1) + " ", low)
    return raw, low


def find_spaces(raw: str, low: str) -> list[Space]:
    spaces: list[Space] = []
    taken: set[int] = set()

    def add(ls: int, le: int, num_pos: int, value: float, start: int, end: int, dims=None) -> None:
        key = _key(low[ls:le])
        kind = KIND.get(key)
        if kind is None or num_pos in taken:
            return
        cap = BIG_MAX_M2 if key in BIG_OK else ROOM_MAX_M2
        if not MIN_M2 <= value <= cap:
            return
        taken.add(num_pos)
        spaces.append(Space(key, raw[ls:le].lower(), value, kind, start, end, dims))

    for m in _LABEL_FIRST.finditer(low):
        gap = m.group("gap")
        if _GAP_BLOCK.search(gap):
            continue
        ls, le = m.span("label")
        inner = list(_LABEL.finditer(gap))
        if inner:  # "au sous-sol : une salle de jeux de 60 m²" -> the size belongs to the nearest label
            ls, le = m.start("gap") + inner[-1].start(), m.start("gap") + inner[-1].end()
        if _key(low[ls:le]) in COUNT_LABELS and _COUNT_BEFORE.search(low[max(0, ls - 8):ls]):
            continue
        add(ls, le, m.start("num"), to_float(m.group("num")), ls, m.end())

    for m in _NUM_FIRST.finditer(low):
        ls, le = m.span("label")
        add(ls, le, m.start("num"), to_float(m.group("num")), m.start(), m.end())

    for m in _DIMS.finditer(low):
        a, b = to_float(m.group("a")), to_float(m.group("b"))
        if min(a, b) < 2.5 or max(a, b) > 40:
            continue
        w_start = max(0, m.start() - 50)
        window = low[w_start:m.start()]
        cut = max(window.rfind(ch) for ch in ".;!?\n")
        if cut >= 0:
            w_start += cut + 1
            window = low[w_start:m.start()]
        labels = list(_LABEL.finditer(window))
        if not labels or _GAP_BLOCK.search(window[labels[-1].end():]):
            continue
        ls, le = w_start + labels[-1].start(), w_start + labels[-1].end()
        dims_key = _key(low[ls:le])
        for sp in spaces:
            if sp.key == dims_key and (sp.start == ls or abs(m.start() - sp.end) <= 25):
                sp.dims = sp.dims or (a, b)
                break
        else:
            add(ls, le, m.start(), round(a * b, 1), ls, m.end(), dims=(a, b))
    return spaces


def find_ceilings(low: str) -> list[tuple[float, int]]:
    found: list[tuple[float, int]] = []
    for pattern in _CEIL:
        for m in pattern.finditer(low):
            h, pos = to_float(m.group("h")), m.start("h")
            if 1.8 <= h <= 15 and all(pos != p for _, p in found):
                found.append((h, pos))
    return found


def find_flags(low: str) -> dict[str, list[int]]:
    flags = {name: [m.start() for m in pattern.finditer(low)] for name, pattern in _FLAGS.items()}
    return {name: positions for name, positions in flags.items() if positions}


def _near(positions, sp: Space, dist: int) -> bool:
    return any(sp.start - dist <= p <= sp.end + dist for p in positions)


def _ceiling_for(sp: Space, ceilings, dist: int = 200):
    best = None
    for h, pos in ceilings:
        d = 0 if sp.start <= pos <= sp.end else min(abs(pos - sp.start), abs(pos - sp.end))
        if d <= dist and (best is None or d < best[0]):
            best = (d, h)
    return best[1] if best else None


def _fmt(x: float) -> str:
    return f"{x:g}"


def _score(sp: Space, ceiling, flags, crit) -> tuple[int, list[str]]:
    s, concerns = 0, []
    need = crit["min_space_m2"]
    if sp.m2 >= need:
        s += 55
    elif sp.m2 >= 0.85 * need:
        s += 35
    elif sp.m2 >= 0.7 * need:
        s += 15
    if sp.kind == "room":
        s += 10
    elif sp.key in BARN_LIKE:
        s += 5
    elif sp.key in UNDERGROUND:
        s -= 5
    elif sp.key in SLOPED:
        s -= 20
        concerns.append("attic: sloped ceilings likely")
    if ceiling is not None:
        if ceiling >= crit["min_ceiling_m"] + 0.4:
            s += 15
        elif ceiling >= crit["min_ceiling_m"]:
            s += 10
        else:
            s -= 25
            concerns.append(f"ceiling {_fmt(ceiling)} m is low")
    else:
        if _near(flags.get("high ceiling", ()), sp, 200):
            s += 10
        if _near(flags.get("low ceiling", ()), sp, 150):
            s -= 15
            concerns.append("low or sloped ceiling mentioned")
        if _near(flags.get("semi-buried", ()), sp, 150):
            s -= 10
            concerns.append("semi-buried")
    if sp.dims:
        length, width = max(sp.dims), min(sp.dims)
        if length >= crit["ideal_length_m"] and width >= crit["ideal_width_m"]:
            s += 10
        elif width < 4:
            s -= 15
            concerns.append(f"only {_fmt(width)} m wide")
    if sp.kind == "room" and _near(flags.get("open kitchen", ()), sp, 150):
        s -= 5
        concerns.append("open kitchen may be part of that area")
    if _near(flags.get("l-shaped", ()), sp, 150):
        s -= 10
        concerns.append("L-shaped")
    if sp.kind == "convertible" and _near(flags.get("pillars", ()), sp, 200):
        s -= 5
        concerns.append("pillars mentioned")
    return s, concerns


def _evidence(raw: str, start: int, end: int, limit: int = 160) -> str:
    tail = raw[end:end + 60]
    stop = re.search(r"[.,;!?\n]", tail)
    if stop:
        end += stop.start()
    return squash(raw[start:end])[:limit]


def facts(text: str, title: str = "") -> dict:
    """Plain facts for any listing: largest space with its size, ceiling, flags."""
    raw, low = _prepare(f"{title}\n{text}" if title else (text or ""))
    spaces, ceilings, flags = find_spaces(raw, low), find_ceilings(low), find_flags(low)
    largest = max(spaces, key=lambda s: (s.m2, s.kind == "room"), default=None)
    if largest:
        ceiling = _ceiling_for(largest, ceilings)
    else:
        ceiling = ceilings[0][0] if len(ceilings) == 1 else None
    unique, seen = [], set()
    for sp in sorted(spaces, key=lambda x: -x.m2):
        if (sp.key, sp.m2) not in seen:
            seen.add((sp.key, sp.m2))
            unique.append({"label": sp.label, "m2": sp.m2, "kind": sp.kind})
    return {
        "largest_space_m2": largest.m2 if largest else None,
        "largest_space_label": largest.label if largest else None,
        "largest_space_kind": largest.kind if largest else None,
        "length_m": max(largest.dims) if largest and largest.dims else None,
        "width_m": min(largest.dims) if largest and largest.dims else None,
        "ceiling_m": ceiling,
        "evidence": _evidence(raw, largest.start, largest.end) if largest else "",
        "flags": sorted(flags),
        "spaces": unique[:10],
    }


def analyze(
    text: str,
    title: str = "",
    *,
    min_space_m2: float = 50,
    ideal_length_m: float = 8.5,
    ideal_width_m: float = 5.0,
    min_ceiling_m: float = 2.6,
    accept_convertible: bool = True,
    full_text: bool = True,
) -> dict:
    """Features for one listing. `full_text=False` means we only have the alert
    snippet, so finding nothing gives the verdict 'unknown' instead of 'unlikely'."""
    crit = {"min_space_m2": min_space_m2, "ideal_length_m": ideal_length_m,
            "ideal_width_m": ideal_width_m, "min_ceiling_m": min_ceiling_m}
    raw, low = _prepare(f"{title}\n{text}" if title else (text or ""))
    spaces = find_spaces(raw, low)
    ceilings = find_ceilings(low)
    flags = find_flags(low)

    scored = []
    for sp in spaces:
        if sp.kind == "convertible" and not accept_convertible:
            continue
        ceiling = _ceiling_for(sp, ceilings)
        s, concerns = _score(sp, ceiling, flags, crit)
        scored.append((s, sp.m2, sp, ceiling, concerns))

    bonus = (20 if "table tennis mention" in flags else 0) + (5 if "games room" in flags else 0)
    hints = HINT_FLAGS & flags.keys()
    if scored:
        scored.sort(key=lambda t: (t[0], t[1]), reverse=True)
        s, _, best, ceiling, concerns = scored[0]
        score = s + bonus
        evidence = _evidence(raw, best.start, best.end)
    else:
        best, ceiling, concerns = None, None, []
        score = (25 if hints else 0) + bonus + (5 if hints and "high ceiling" in flags else 0)
        first = min((p for name in (hints or flags.keys()) for p in flags[name]), default=None)
        evidence = squash(raw[max(0, first - 40):first + 80]) if first is not None else ""
    score = max(0, min(100, int(score)))

    summary, seen = [], set()
    for sp in sorted(spaces, key=lambda x: -x.m2):  # the title often repeats the first line
        if (sp.key, sp.m2) not in seen:
            seen.add((sp.key, sp.m2))
            summary.append({"label": sp.label, "m2": sp.m2, "kind": sp.kind})

    has_evidence = best is not None or bool(hints) or "table tennis mention" in flags or full_text
    if not has_evidence:
        verdict = "unknown"
    else:
        verdict = "strong" if score >= 70 else "possible" if score >= 45 else "unlikely"

    return {
        "best_space_m2": best.m2 if best else None,
        "best_space_label": best.label if best else None,
        "best_space_kind": best.kind if best else None,
        "length_m": max(best.dims) if best and best.dims else None,
        "width_m": min(best.dims) if best and best.dims else None,
        "ceiling_m": ceiling,
        "fit_score": score,
        "verdict": verdict,
        "evidence": evidence,
        "summary": "",
        "flags": sorted(flags),
        "concerns": concerns,
        "spaces": summary[:8],
        "extractor": "rules",
    }
