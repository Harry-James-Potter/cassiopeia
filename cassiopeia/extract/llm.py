"""Claude as the analyst.

- analyze_listing(): reads one listing (text, plus photos and floor plans when
  there are any), writes a structured profile of it, checks it against your
  saved searches requirement by requirement, and drafts an application message
  for rentals.
- parse_query(): turns a question into search filters (RAG step 1).
- answer(): answers from the retrieved listings, citing them (RAG step 3).

Plain HTTPS, no SDK, structured JSON outputs."""
from __future__ import annotations

import json
import re
import urllib.error
import urllib.request

from ..matching import requirement_items

API_URL = "https://api.anthropic.com/v1/messages"
_VERDICTS = ["strong", "possible", "unlikely", "unknown"]


def _nullable(kind: str) -> dict:
    return {"type": [kind, "null"]}


def _obj(props: dict) -> dict:
    return {"type": "object", "properties": props, "required": list(props), "additionalProperties": False}


def _enum(*values: str) -> dict:
    return {"type": "string", "enum": list(values)}


def _list(item: dict) -> dict:
    return {"type": "array", "items": item}


_STR, _NUM, _INT, _OPT = {"type": "string"}, _nullable("number"), _nullable("integer"), _nullable("string")

PROFILE_SCHEMA = _obj({
    "summary": _STR,
    "largest_space": _obj({
        "name": _STR, "kind": _enum("room", "convertible", "none"),
        "area_m2": _NUM, "length_m": _NUM, "width_m": _NUM, "ceiling_m": _NUM,
        "size_source": _enum("text", "floor_plan", "none"),
    }),
    "spaces": _list(_obj({
        "name": _STR, "kind": _enum("room", "convertible", "outdoor"), "level": _OPT,
        "area_m2": _NUM, "ceiling_m": _NUM, "notes": _OPT,
    })),
    "property": _obj({
        "condition": _enum("new", "good", "refresh", "renovate", "unknown"),
        "year_built": _INT,
        "energy_class": _enum("A", "B", "C", "D", "E", "F", "G", "unknown"),
        "heating": _OPT, "bathrooms": _INT, "levels": _INT, "floor": _INT,
        "elevator": _nullable("boolean"), "furnished": _nullable("boolean"),
        "outdoor": _OPT, "parking": _OPT,
    }),
    "costs": _obj({"monthly_charges": _NUM, "property_tax_year": _NUM, "deposit": _NUM, "agency_fees": _OPT}),
    "location": _obj({"environment": _enum("city", "suburb", "village", "countryside", "unknown"), "notes": _OPT}),
    "pros": _list(_STR),
    "cons": _list(_STR),
    "red_flags": _list(_STR),
    "questions_for_agent": _list(_STR),
    "application_message": _OPT,
    "evaluations": _list(_obj({
        "watch_id": _STR,
        "why": _STR,
        "requirements": _list(_obj({
            "id": _STR, "status": _enum("met", "likely", "unknown", "not_met"), "evidence": _STR, "note": _STR,
        })),
    })),
})

QUERY_SCHEMA = _obj({
    "keywords": _STR,
    "transaction": _enum("buy", "rent", "any"),
    "min_space_m2": _NUM,
    "max_price": _INT,
    "near": _OPT,
    "radius_km": _NUM,
    "kind": _enum("room", "convertible", "any"),
    "verdicts": _list(_enum(*_VERDICTS)),
})

SYSTEM_PROFILE = """You are the user's property analyst for the French market. You read one listing (text, and sometimes photos or a floor plan), write a structured profile of it so the user does not have to read it, and check it against the user's saved searches.

About the user:
{me}
{feedback}
Rules:
- Use only facts from the listing and its images. Never invent a figure (size, year, energy class, charges): use null or "unknown".
- largest_space: the biggest room or space, spaces to convert included. If a floor plan shows its dimensions, use them and set size_source to "floor_plan".
- evaluations: one entry per saved search listed below, with one entry per requirement id. status: "met" when the listing says so, "likely" when it strongly suggests it, "unknown" when it does not say, "not_met" when it contradicts it. evidence: the exact French words from the listing that support the status, or "photo: ..." when it comes from an image; empty when unknown. note: a few words in {language}. why: one sentence in {language} on how well the listing fits that search.
- questions_for_agent: 2 to 5 short questions in French that would settle the unknown requirements and the important missing information.
- application_message: only for a rental, a short and warm message in French from the user to the landlord or agency, using the user's profile (situation, move-in date, guarantor...) and one specific detail of the listing; null for a sale.
- Write summary, pros, cons, red_flags, why and notes in {language}, briefly."""

SYSTEM_QUERY = """Turn a property search request (French or English) into filters for a database of French listings to rent or buy.
- keywords: what to search for, rewritten as a short French phrase (for example "grange à aménager", "appartement avec balcon"); empty if the request has only filters.
- transaction: buy, rent, or any. min_space_m2: minimum size of the largest room or space, if given. max_price: in euros (monthly for a rental), if given.
- near: a French town or postcode, if given, with radius_km if given.
- kind: room (usable as it is), convertible (garage, barn, basement...) or any.
- verdicts: match verdicts to keep; empty means all."""

SYSTEM_ANSWER = """You help a user go through the French property listings (to rent or buy) that their radar collected and analysed.

About the user:
{me}

Answer using only the listings below. Each listing starts with its id in square brackets: cite a listing with that id, like [leboncoin-3123456789], every time you mention it. If none fits, say so plainly and say what is missing. Be concise and concrete (prices, sizes, towns, requirements met or not, price versus the market, commute, red flags). When comparing, use one short bullet per listing. Answer in {language}."""


class ClaudeError(RuntimeError):
    pass


def _parse_json(text: str):
    text = (text or "").strip()
    try:
        return json.loads(text)
    except ValueError:
        start, end = text.find("{"), text.rfind("}")
        if start >= 0 and end > start:
            try:
                return json.loads(text[start:end + 1])
            except ValueError:
                pass
    raise ClaudeError(f"no JSON in the reply: {text[:200]!r}")


def _sort_images(images) -> list[str]:
    """Floor plans first: they carry the dimensions."""
    images = [u for u in images or [] if isinstance(u, str) and u.startswith(("http://", "https://"))]
    return sorted(images, key=lambda u: 0 if re.search(r"plan", u, re.I) else 1)


def watches_block(watches) -> str:
    lines = []
    for w in watches:
        lines.append(f"[{w.id}] {w.transaction} — {w.name or w.id}")
        items = requirement_items(w)
        lines.extend(f"  {i['id']}: {i['text']}{' (nice to have)' if i['nice'] else ''}" for i in items)
        if not items:
            lines.append("  (no requirements)")
    return "\n".join(lines)


class ClaudeAnalyzer:
    def __init__(self, api_key: str, model: str = "claude-haiku-5-5", api_version: str = "2026-10-21",
                 workspace_id: str = "", timeout: float = 90, opener=None, answer_model: str = "",
                 max_images: int = 4, language: str = "English"):
        if not api_key:
            raise ValueError("missing Anthropic API key")
        self.api_key, self.model, self.api_version = api_key, model, api_version
        self.answer_model = answer_model or model
        self.workspace_id, self.timeout = workspace_id, timeout
        self.max_images, self.language = max_images, language
        self._open = opener or urllib.request.urlopen
        self.last_error = ""

    def _post(self, body: dict) -> dict:
        headers = {"x-api-key": self.api_key, "anthropic-version": self.api_version,
                   "content-type": "application/json"}
        if self.workspace_id:
            headers["anthropic-workspace-id"] = self.workspace_id
        req = urllib.request.Request(API_URL, data=json.dumps(body).encode(), headers=headers, method="POST")
        try:
            with self._open(req, timeout=self.timeout) as resp:
                return json.loads(resp.read())
        except urllib.error.HTTPError as e:
            raise ClaudeError(f"HTTP {e.code}: {(e.read() or b'')[:300].decode('utf-8', 'replace')}") from None

    def message(self, system: str, text: str, schema: dict | None = None, images=(), max_tokens: int = 3000,
                model: str = ""):
        """One request. Returns parsed JSON when a schema is given, else the text."""
        content = [{"type": "image", "source": {"type": "url", "url": u}} for u in images]
        body = {"model": model or self.model, "max_tokens": max_tokens, "system": system,
                "messages": [{"role": "user", "content": [*content, {"type": "text", "text": text}] if content else text}]}
        if schema:
            body["output_config"] = {"format": {"type": "json_schema", "schema": schema}}
        try:
            data = self._post(body)
        except ClaudeError as e:
            if not str(e).startswith("HTTP 400"):
                raise
            # An image the API could not fetch, or no structured outputs here: retry text-only, plain JSON.
            body.pop("output_config", None)
            body["messages"][0]["content"] = text + (
                f"\n\nReply with only a JSON object that follows this JSON schema:\n{json.dumps(schema)}" if schema else "")
            data = self._post(body)
        reply = "".join(b.get("text", "") for b in data.get("content", []) if b.get("type") == "text")
        return _parse_json(reply) if schema else reply.strip()

    def analyze_listing(self, title: str, description: str, basics: dict, facts: dict, watches=(),
                        me_profile: str = "", feedback=(), images=()):
        lines = [f'- {f.get("status")} "{(f.get("title") or "")[:80]}": {f.get("note")}' for f in feedback if f.get("note")]
        feedback_text = ("\nEarlier decisions by the user (learn their taste from them):\n" + "\n".join(lines) + "\n"
                         if lines else "")
        system = SYSTEM_PROFILE.format(me=me_profile.strip() or "(no profile given)", feedback=feedback_text,
                                       language=self.language)
        facts_text = "\n".join(f"{k}: {v}" for k, v in (basics or {}).items()
                               if v not in (None, "", [], {}) and k not in ("images", "location"))
        hints = {k: facts.get(k) for k in ("largest_space_label", "largest_space_m2", "ceiling_m", "flags")}
        text = (f"Listing: {title}\n{facts_text}\n\nDescription:\n<<<\n{description[:10000]}\n>>>\n\n"
                f"Automatic pre-analysis by simple rules, may be wrong: {json.dumps(hints, ensure_ascii=False)}\n\n"
                f"Saved searches to check:\n{watches_block(watches) if watches else '(none)'}")
        try:
            self.last_error = ""
            return self.message(system, text, PROFILE_SCHEMA, images=_sort_images(images)[:self.max_images])
        except (ClaudeError, OSError, ValueError) as e:
            self.last_error = str(e)
            return None

    def parse_query(self, text: str):
        try:
            self.last_error = ""
            return self.message(SYSTEM_QUERY, text, QUERY_SCHEMA, max_tokens=400)
        except (ClaudeError, OSError, ValueError) as e:
            self.last_error = str(e)
            return None

    def answer(self, question: str, context: str, me_profile: str = "") -> str | None:
        system = SYSTEM_ANSWER.format(me=me_profile.strip() or "(no profile given)", language=self.language)
        try:
            self.last_error = ""
            return self.message(system, f"Listings:\n\n{context}\n\nQuestion: {question}",
                                max_tokens=1500, model=self.answer_model)
        except (ClaudeError, OSError, ValueError) as e:
            self.last_error = str(e)
            return None


_NUMBERS = re.compile(r"\d{1,3}(?: \d{3})?(?:[.,]\d{1,2})?")


def _size_in_text(area: float, text: str) -> bool:
    """Guard against invented sizes: the area, or length x width, must be in the text."""
    nums = [float(n.replace(" ", "").replace(",", ".")) for n in _NUMBERS.findall(text or "")]
    if any(abs(n - area) <= 1.0 for n in nums):
        return True
    sides = [n for n in nums if 2 <= n <= 40]
    return any(abs(a * b - area) <= 1.5 for i, a in enumerate(sides) for b in sides[i + 1:])


def largest_space(profile: dict | None, facts: dict, text: str) -> dict:
    """The biggest space, from Claude when its size is backed by the text or a floor plan, else from the rules."""
    space = (profile or {}).get("largest_space") or {}
    area = space.get("area_m2")
    if area and space.get("kind") != "none" and (space.get("size_source") == "floor_plan" or _size_in_text(float(area), text)):
        return {"label": space.get("name"), "m2": area, "kind": space.get("kind"), "length_m": space.get("length_m"),
                "width_m": space.get("width_m"), "ceiling_m": space.get("ceiling_m") or facts.get("ceiling_m"),
                "source": space.get("size_source")}
    if facts.get("largest_space_m2"):
        return {"label": facts.get("largest_space_label"), "m2": facts["largest_space_m2"],
                "kind": facts.get("largest_space_kind"), "length_m": facts.get("length_m"),
                "width_m": facts.get("width_m"), "ceiling_m": facts.get("ceiling_m"), "source": "rules"}
    return {}
