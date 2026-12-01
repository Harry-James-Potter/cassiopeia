"""Pull price, surface, land, rooms, postcode, town and property type out of
listing text. The title is read first (it is usually the cleanest), then the body."""
from __future__ import annotations

import re

from ..textnorm import fold, to_float

_PRICE = re.compile(
    r"(?<![\d])(\d{1,3}(?:[ .]\d{3}){1,2}|\d{5,8})\s?(?:€|euros?(?![a-z])|eur(?![a-z]))(?!\s?/\s?m)"
)
_SURFACES = (
    re.compile(r"(?:surface|superficie)\s+(?:habitable\s+|totale\s+)?(?:de\s+|d'environ\s+|d'env\s+|environ\s+|:\s*)?"
               r"(\d{2,4}(?:[.,]\d{1,2})?)\s?m2"),
    re.compile(r"(?<![\d.,])(\d{2,4}(?:[.,]\d{1,2})?)\s?m2\s+(?:habitables?|hab(?![a-z])|de surface habitable|"
               r"environ habitables?)"),
    re.compile(
        r"(?<![a-z])(?:maison|villa|longere|pavillon|propriete|loft|appartement|duplex|triplex|chalet|ferme|"
        r"batisse|demeure|mas|bastide|studio|[tf][1-9])(?![a-z0-9])[^.\n]{0,40}?(?<![\d.,])(\d{2,4}(?:[.,]\d{1,2})?)\s?m2"
    ),
)
_LAND = (
    re.compile(r"(?<![a-z])(?:terrain|parcelle|jardin)(?![a-z])[^.\n\d]{0,25}?(\d{1,3}(?: \d{3})*(?:[.,]\d+)?)\s?"
               r"(m2|ha|hectares?|ares?)(?![a-z0-9])"),
    re.compile(r"(?<![\d.,])(\d{1,3}(?: \d{3})*(?:[.,]\d+)?)\s?(m2|ha|hectares?|ares?)\s+de\s+(?:terrain|parcelle|jardin)"),
    re.compile(r"(?<![\d.,])(\d{1,3}(?:[.,]\d+)?)\s?(ha|hectares?)(?![a-z0-9])"),  # hectares are always land
)
_ROOMS = re.compile(r"(?<![\d])(\d{1,2})\s?pieces?(?![a-z])|(?<![a-z0-9])[tf](\d{1,2})(?![\d])")
_BEDROOMS = re.compile(r"(?<![\d])(\d{1,2})\s?chambres?(?![a-z])")
_POSTCODE_PAREN = re.compile(r"\((\d{5})\)")
_POSTCODE = re.compile(r"(?<![\d])((?:0[1-9]|[1-8]\d|9[0-8])\d{3})(?![\d])(?!\s?(?:€|eur|m2))")
_TOWN = r"([A-ZÀ-Ý][\w'’]*(?:[ \-](?:[A-ZÀ-Ý][\w'’]*|de|du|des|la|le|les|sur|sous|en|aux|lès|l'|d'))*)"
_CITY_PAREN = re.compile(_TOWN + r"\s*\(\s*(\d{5}|\d{2}|2[AB])\s*\)")
_CITY_PC = re.compile(_TOWN + r"\s+(\d{5})(?![\d])")
_TYPES = (
    ("loft", re.compile(r"(?<![a-z])loft(?![a-z])")),
    ("maison", re.compile(r"(?<![a-z])(?:maison|villa|longere|pavillon|corps de ferme|ferme|propriete|chalet|mas|"
                          r"bastide|demeure|batisse)(?![a-z])")),
    ("appartement", re.compile(r"(?<![a-z])(?:appartement|duplex|triplex|studio)(?![a-z])|(?<![a-z0-9])[tf][1-9](?![a-z0-9])")),
    ("immeuble", re.compile(r"(?<![a-z])immeuble(?![a-z])")),
    ("terrain", re.compile(r"(?<![a-z])terrain a batir(?![a-z])")),
    ("local", re.compile(r"(?<![a-z])local (?:commercial|professionnel|d'activite)(?![a-z])")),
)


_AMOUNT = r"(\d{1,2}[ .]\d{3}|\d{2,5})(?:[.,]\d{1,2})?\s?(?:€|euros?(?![a-z])|eur(?![a-z]))"
_RENTS = (
    re.compile(r"loyer[^\d\n]{0,30}?" + _AMOUNT),
    re.compile(r"(?<![\d])" + _AMOUNT + r"\s*(?:/\s*mois|par mois|mensuel|cc(?![a-z])|c\.c\.|hc(?![a-z])|h\.c\.|"
               r"charges comprises|hors charges)"),
)
_CHARGES = re.compile(r"(?:provisions? (?:sur|pour) charges|charges(?! comprises)(?: locatives)?)[^\d\n]{0,20}?" + _AMOUNT)
_PLUS_CHARGES = re.compile(r"\+\s*" + _AMOUNT + r"\s*(?:de\s+|d')?(?:charges|provisions?)")  # "820 € + 60 € de charges"
_DEPOSIT = re.compile(r"(?:depot de garantie|caution)[^\d\n]{0,20}?" + _AMOUNT)
_CC = re.compile(r"(?<![a-z])(?:cc|c\.c\.|charges comprises)(?![a-z])")
_HC = re.compile(r"(?<![a-z])(?:hc|h\.c\.|hors charges)(?![a-z])")
_FURNISHED = re.compile(r"(?<![a-z])meuble(?:e|s|es)?(?![a-z])")
_UNFURNISHED = re.compile(r"non[\s-]meuble|location vide|loue vide")
_FLOOR = re.compile(r"(?<![\d])(\d{1,2})\s?(?:e|er|eme|ieme)\s+etage|etage\s*:?\s*(\d{1,2})(?!\d)")
_URL_RENT = re.compile(r"/locations?/|/location/|detail-location|/louer|a-louer", re.I)
_URL_BUY = re.compile(r"ventes_immobilieres|/achat/|/vente/|detail-vente|/acheter|a-vendre", re.I)
_RENT_CUES = re.compile(r"loyer|/\s*mois|par mois|a louer|charges comprises|depot de garantie|(?<![a-z])(?:cc|hc)(?![a-z])|"
                        r"(?<![a-z])bail(?![a-z])|colocation")
_BUY_CUES = re.compile(r"a vendre|prix de vente|(?<![a-z])fai(?![a-z])|honoraires|frais de notaire|taxe fonciere|"
                       r"(?<![a-z])vente(?![a-z])|acquereur|viager")


def detect_transaction(url: str, text: str) -> str | None:
    """'rent' or 'buy', from the portal's URL first, then from words in the text."""
    if _URL_RENT.search(url or ""):
        return "rent"
    if _URL_BUY.search(url or ""):
        return "buy"
    low = fold(text or "")
    rent, buy = len(_RENT_CUES.findall(low)), len(_BUY_CUES.findall(low))
    if rent > buy:
        return "rent"
    if buy > rent:
        return "buy"
    if _price(low):  # no cue word, but a price only a purchase can have (PAP pages, say)
        return "buy"
    return None


def _amount(m) -> int:
    return int(re.sub(r"[ .]", "", m.group(1)))


def _price(low: str):
    for m in _PRICE.finditer(low):
        value = int(re.sub(r"[ .]", "", m.group(1)))
        if 15_000 <= value <= 30_000_000:
            return value
    return None


def _rent(low: str):
    for pattern in _RENTS:
        for m in pattern.finditer(low):
            value = _amount(m)
            if 100 <= value <= 15_000:
                return value
    return None


def _rent_details(low: str) -> dict:
    out: dict = {}
    if (m := _PLUS_CHARGES.search(low)) and 0 < _amount(m) < 2000:
        out["charges"], out["charges_included"] = _amount(m), False
    elif (m := _CHARGES.search(low)) and 0 < _amount(m) < 2000:
        out["charges"] = _amount(m)
    if (m := _DEPOSIT.search(low)) and 0 < _amount(m) < 30000:
        out["deposit"] = _amount(m)
    if _CC.search(low):
        out["charges_included"] = True
    elif _HC.search(low):
        out["charges_included"] = False
    if _UNFURNISHED.search(low):
        out["furnished"] = False
    elif _FURNISHED.search(low):
        out["furnished"] = True
    return out


def _surface(low: str):
    for pattern in _SURFACES:
        for m in pattern.finditer(low):
            value = to_float(m.group(1))
            if 15 <= value <= 3000:
                return value
    return None


def _land(low: str):
    for pattern in _LAND:
        for m in pattern.finditer(low):
            value, unit = to_float(m.group(1)), m.group(2)
            if unit.startswith("h"):
                value *= 10_000
            elif unit.startswith("are"):
                value *= 100
            if 10 <= value <= 10_000_000:
                return value
    return None


def parse_basics(title: str, text: str, transaction: str | None = None) -> dict:
    """Facts from the text. For rentals, `price` is the monthly rent."""
    out: dict = {}
    if transaction:
        out["transaction"] = transaction
    for low in (fold(title or ""), fold(text or "")):
        if "price" not in out and (price := (_rent(low) if transaction == "rent" else _price(low))):
            out["price"] = price
        if transaction == "rent":
            for key, value in _rent_details(low).items():
                out.setdefault(key, value)
        if "floor" not in out and (m := _FLOOR.search(low)):
            out["floor"] = int(m.group(1) or m.group(2))
        elif "floor" not in out and re.search(r"rez[\s-]de[\s-]chaussee|(?<![a-z])rdc(?![a-z])", low) and \
                re.search(r"appartement|studio|duplex", low):
            out["floor"] = 0
        if "surface_m2" not in out and (surface := _surface(low)):
            out["surface_m2"] = surface
        if "land_m2" not in out and (land := _land(low)):
            out["land_m2"] = land
        if "rooms" not in out and (m := _ROOMS.search(low)):
            rooms = int(m.group(1) or m.group(2))
            if 1 <= rooms <= 30:
                out["rooms"] = rooms
        if "bedrooms" not in out and (m := _BEDROOMS.search(low)):
            out["bedrooms"] = int(m.group(1))
        if "property_type" not in out:
            for name, pattern in _TYPES:
                if pattern.search(low):
                    out["property_type"] = name
                    break
        if "postcode" not in out and (m := _POSTCODE_PAREN.search(low) or _POSTCODE.search(low)):
            out["postcode"] = m.group(1)
    for raw in (title or "", text or ""):
        m = _CITY_PAREN.search(raw) or _CITY_PC.search(raw)
        if m:
            out["city"] = m.group(1).strip()
            if len(m.group(2)) == 5:
                out.setdefault("postcode", m.group(2))
            break
    return out
