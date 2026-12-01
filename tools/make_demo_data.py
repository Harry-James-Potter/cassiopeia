#!/usr/bin/env python3
"""Turns the prototype's sample watches and listings (prototype/src/data.js) into the JSON the server sends, so the iPhone
app's demo mode reads exactly what a real server would. Scores come from the server's own rules (cassiopeia.matching).

    python3 tools/make_demo_data.py

Needs Node (to read data.js). Writes CassiopeiaKit/Sources/CassiopeiaKit/Resources/demo.json.
"""
import json
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from cassiopeia.commute import commute_line  # noqa: E402
from cassiopeia.market import market_line  # noqa: E402
from cassiopeia.matching import score, verify_quote  # noqa: E402

READ = """
const vm = require("vm"), fs = require("fs");
const ctx = {}; vm.createContext(ctx);
vm.runInContext(fs.readFileSync(process.argv[1], "utf8") + "\\n;this.out = { SEED_WATCHES, SEED_LISTINGS, PUSH_LISTING, CANNED, SEED_PROFILE, SEED_PLACES };", ctx);
process.stdout.write(JSON.stringify(ctx.out));
"""
raw = json.loads(subprocess.run(["node", "-e", READ, str(ROOT / "prototype/src/data.js")], check=True, capture_output=True, text=True).stdout)
FR = {"maison": "Maison", "appartement": "Appartement", "loft": "Loft"}
COLOUR_KEYS = ("sky", "wall", "roof", "floor", "door", "wood", "metal")


def watch_json(w):
    return {"id": w["id"], "name": w["name"], "transaction": w["transaction"], "min_score": w.get("min_score"),
            "requirements": [{"id": r["id"], "text": r["text"], "nice": bool(r.get("nice"))} for r in w["requirements"]],
            "fit_object": w.get("fit"),
            "filters": {"types": w.get("types"), "max_price": w.get("max_price"), "min_surface_m2": w.get("min_surface"),
                        "min_rooms": w.get("min_rooms"), "center": w.get("center"), "radius_km": w.get("radius_km"),
                        "postcode_prefixes": []}}


def match_json(w, l):
    statuses = []
    for r in w["requirements"]:
        c = (l.get("checks") or {}).get(r["id"]) or {"s": "unknown", "q": "", "note": ""}
        entry = {"id": r["id"], "text": r["text"], "nice": bool(r.get("nice")), "status": c["s"], "evidence": c.get("q") or "", "note": c.get("note") or ""}
        if entry["status"] != "unknown" and not verify_quote(entry["evidence"], l["description"]):
            entry["status"] = {"met": "likely", "likely": "unknown", "not_met": "unknown"}[entry["status"]]
            entry["note"] = (entry["note"] + "; " if entry["note"] else "") + "quote not found in the listing"
        statuses.append(entry)
    value, verdict = score(statuses)
    return {"watch": w["id"], "name": w["name"], "transaction": w["transaction"], "score": value, "verdict": verdict,
            "why": l.get("summary", ""), "met": sum(s["status"] == "met" for s in statuses), "total": len(statuses), "requirements": statuses}


def listing_json(l, watches):
    w = watches[l["watch"]]
    m = match_json(w, l)
    market = None
    if l.get("market"):
        mk = l["market"]
        market = {**mk, "delta_pct": round((mk["price_m2"] / mk["median_m2"] - 1) * 100, 1)}
    history = [{"date": "2026-11-20T09:00:00Z", "price": l["was"]}, {"date": "2026-11-27T09:00:00Z", "price": l["price"]}] if l.get("was") else []
    return {
        "id": l["id"], "url": None, "source": l["source"],
        "title": f"{FR.get(l['type'], 'Bien')} {l.get('rooms', '')} pièces {l.get('surface', '')} m²".replace("  ", " "),
        "transaction": l["transaction"], "property_type": l["type"], "price": l["price"], "charges": l.get("charges"),
        "charges_included": l.get("charges_included"), "deposit": l.get("deposit"), "furnished": None, "floor": l.get("floor"),
        "surface_m2": l.get("surface"), "rooms": l.get("rooms"), "land_m2": l.get("land"), "city": l["town"], "postcode": l["postcode"],
        "image": None, "images": [], "text_source": l.get("text_source", "page"), "status": l.get("status", "new"),
        "status_note": l.get("note", ""), "first_seen": None, "minutes_ago": l["minutesAgo"], "seen": bool(l.get("seen")),
        "price_history": history, "match": m, "matches": [{k: m[k] for k in ("watch", "name", "score", "verdict")}],
        "space": l.get("space"), "market": market, "market_line": market_line(market),
        "commute": l.get("commute") or [], "commute_line": commute_line(l.get("commute") or []),
        "summary": l.get("summary", ""), "pros": [], "cons": l.get("cons") or [], "red_flags": l.get("flags") or [],
        "questions": l.get("questions") or [], "application_message": l.get("message") if l["transaction"] == "rent" else None,
        "energy": l.get("energy"), "condition": None, "analyzed": True, "description": l["description"],
        "placeholders": [[p[k] for k in COLOUR_KEYS if isinstance(p.get(k), str) and p[k].startswith("#")] for p in l.get("photos") or []],
    }


watches = {w["id"]: w for w in raw["SEED_WATCHES"]}
out = {
    "watches": [watch_json(w) for w in raw["SEED_WATCHES"]],
    "listings": [listing_json(l, watches) for l in raw["SEED_LISTINGS"]],
    "incoming": listing_json(raw["PUSH_LISTING"], watches),
    "canned": raw["CANNED"],
    "profile": raw["SEED_PROFILE"],
    "places": raw["SEED_PLACES"],
}
dest = ROOT / "CassiopeiaKit/Sources/CassiopeiaKit/Resources/demo.json"
dest.write_text(json.dumps(out, ensure_ascii=False, indent=1) + "\n")
for l in out["listings"] + [out["incoming"]]:
    print(f"{l['id']:18} {l['match']['score']:3} {l['match']['verdict']:9} {l['status']}")
print("wrote", dest.relative_to(ROOT))
