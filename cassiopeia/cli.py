"""Cassiopeia command line.

  setup            create the Elasticsearch indices and install the alerts
  run              watch the mailbox forever (what Docker runs)
  once             check the mailbox once
  web              start the web app
  watches          show your watches and their requirements
  market sync      download past sales (DVF) and the rent map for the price check
  ask QUESTION     ask Claude about your listings, e.g. ask "compare my 3 best flats"
  search ...       search, e.g. search "appartement balcon louer max 1100"
  show ID          print everything stored about a listing
  add URL          add a listing by hand (optionally with its text)
  mark ID STATUS   new, interesting, visited, rejected (--note "why")
  reanalyze [ID]   run Claude and the checks again on one listing, or --all
  score [FILE]     facts the rules find in a description (stdin or file), no index needed
  alerts           list the installed alerts
  test-notify      send a test push"""
from __future__ import annotations

import argparse
import json
import os
import sys
from pathlib import Path

from . import __version__
from .alerts import Notifier, install_alerts
from .commute import Commute
from .config import load_config, secret
from .embeddings import Embedder
from .es import ES
from .extract import rules
from .extract.llm import ClaudeAnalyzer
from .fetch import Fetcher
from .geo import Geo
from .market import Market
from .matching import requirement_items
from .pipeline import STATUSES, Radar
from .rag import Assistant
from .search import build_query, format_hit, parse_nl_query
from .sources.email_alerts import Mailbox
from .sources.portals import portals_from_config


def _warn(msg: str) -> None:
    print(f"[cassiopeia] {msg}", file=sys.stderr)


def _es(cfg) -> ES:
    e = cfg.elasticsearch
    dims = cfg.embeddings.dims if cfg.embeddings.enabled else 0
    return ES(e.url, e.username, secret(e.password_env), secret(e.api_key_env), e.index_prefix, dims=dims)


def _geo(cfg) -> Geo:
    return Geo(Path(cfg.data_dir) / "geo_cache.json")


def _market(cfg) -> Market:
    return Market(Path(cfg.data_dir) / "market.sqlite", log=_warn)


def _commute(cfg) -> Commute | None:
    return Commute(cfg.places, Path(cfg.data_dir) / "commute_cache.json", log=_warn) if cfg.places else None


def _llm(cfg):
    if not cfg.llm.enabled:
        return None
    key = secret(cfg.llm.api_key_env)
    if not key:
        _warn(f"Claude is enabled but ${cfg.llm.api_key_env} is empty: no analysis, no checklists, no answers")
        return None
    c = cfg.llm
    return ClaudeAnalyzer(key, c.model, c.api_version, c.workspace_id, answer_model=c.answer_model,
                          max_images=c.max_images, language=cfg.me.language)


def _embedder(cfg):
    e = cfg.embeddings
    if not e.enabled:
        return None
    try:
        return Embedder(e.provider, e.model, secret(e.api_key_env), e.base_url, e.dims)
    except ValueError as err:
        _warn(f"embeddings off ({err}): keyword search only")
        return None


def _notifier(cfg) -> Notifier:
    n = cfg.notify
    return Notifier(n.ntfy_server, n.ntfy_topic, secret(n.ntfy_token_env), secret(n.telegram_token_env),
                    n.telegram_chat_id)


def _mailbox(cfg) -> Mailbox:
    m = cfg.mailbox
    if not (m.enabled and m.user):
        raise SystemExit("No mailbox: set [mailbox] user in config.toml")
    password = secret(m.password_env)
    if not password:
        raise SystemExit(f"Set ${m.password_env} (mailbox password or app password) in .env")
    return Mailbox(m.host, m.user, password, m.folder, m.port, Path(cfg.data_dir) / "mailbox_state.json",
                   m.first_run_days)


def _radar(cfg, es, mailbox=None, llm=None, embedder=None) -> Radar:
    fetcher = Fetcher(cfg.fetch.user_agent, cfg.fetch.min_delay_s, cfg.fetch.timeout_s) if cfg.fetch.enabled else None
    return Radar(cfg, es, _notifier(cfg), fetcher=fetcher, geo=_geo(cfg), llm=llm, mailbox=mailbox,
                 extra_portals=portals_from_config(cfg.portals), embedder=embedder, market=_market(cfg),
                 commute=_commute(cfg))


def _setup(cfg, es):
    es.wait_until_ready()
    created = es.ensure_indices()
    if not cfg.watches:
        _warn("no [[watch]] in config.toml: listings are stored and searchable, but nothing is checked or pushed")
    return created, install_alerts(es, cfg)


def cmd_setup(cfg, args):
    created, alerts = _setup(cfg, _es(cfg))
    print("indices created: " + (", ".join(created) or "none (already there, mappings updated)"))
    for a in alerts:
        print(f"alert {a['id']}: {a['alert_name']} (priority {a['priority']})")


def cmd_run(cfg, args, once=False):
    es = _es(cfg)
    _setup(cfg, es)
    radar = _radar(cfg, es, _mailbox(cfg), _llm(cfg), _embedder(cfg))
    if once:
        print(radar.poll_once())
    else:
        radar.run_forever()


def cmd_web(cfg, args):
    from .web import Api, serve  # imported here: the worker does not need it

    es = _es(cfg)
    _setup(cfg, es)
    llm, embedder = _llm(cfg), _embedder(cfg)
    radar = _radar(cfg, es, llm=llm, embedder=embedder)
    api = Api(cfg, es, Assistant(cfg, es, llm=llm, embedder=embedder, geo=_geo(cfg)), radar)
    serve(cfg, api, args.host or cfg.web.host, args.port or cfg.web.port)


def cmd_watches(cfg, args):
    if not cfg.watches:
        print("No watches yet: add [[watch]] blocks to config.toml")
    for w in cfg.watches:
        state = "" if w.enabled else " (off)"
        print(f"{w.id}: {w.name or w.id} [{w.transaction}{', max ' + format(w.max_price, 'g') + ' €' if w.max_price else ''}]"
              f" push from {w.min_score}/100{state}")
        for item in requirement_items(w):
            print(f"   {item['id']}: {item['text']}{' (nice to have)' if item['nice'] else ''}")


def cmd_market(cfg, args):
    market, m = _market(cfg), cfg.market
    if not m.dvf_departements:
        _warn("set [market] dvf_departements in config.toml, e.g. [\"44\"]")
    else:
        print(f"past sales: {market.sync_dvf(m.dvf_departements, m.dvf_years, m.dvf_base_url)} loaded")
    if m.rent_map:
        print(f"rent map: {market.sync_rent_map(m.rent_map_dataset)} town indicators loaded")


def cmd_ask(cfg, args):
    question = " ".join(args.question).strip()
    if not question:
        raise ValueError("ask what? e.g. cassiopeia ask \"which flats near a tram stop are under 1000 € a month?\"")
    es = _es(cfg)
    es.ensure_indices()
    out = Assistant(cfg, es, llm=_llm(cfg), embedder=_embedder(cfg), geo=_geo(cfg)).ask(question, size=args.limit)
    if out["answer"]:
        print(out["answer"], end="\n\n")
    print(f"Listings used ({len(out['hits'])}):")
    for hit in out["hits"]:
        print(format_hit(hit))


def cmd_add(cfg, args):
    text = args.text
    if args.text_file:
        text = sys.stdin.read() if args.text_file == "-" else Path(args.text_file).read_text(encoding="utf-8")
    es = _es(cfg)
    _setup(cfg, es)
    doc = _radar(cfg, es, llm=_llm(cfg), embedder=_embedder(cfg)).add_url(args.url, text=text, title=args.title)
    _print_listing(f"{doc['source']}-{doc['source_id']}", doc)


def _print_listing(doc_id: str, doc: dict) -> None:
    a = doc.get("analysis") or {}
    out = {"id": doc_id, "url": doc.get("url"), "title": doc.get("title"), "transaction": doc.get("transaction"),
           "price": doc.get("price"), "surface_m2": doc.get("surface_m2"), "town": doc.get("city"),
           "status": doc.get("status"), "text_source": doc.get("text_source"),
           "largest_space": f"{doc.get('largest_space_label')} {doc['largest_space_m2']:g} m²" if doc.get("largest_space_m2") else None,
           "matches": [{"watch": m["watch"], "score": m["score"], "verdict": m["verdict"],
                        "requirements": [f"{r['status']}: {r['text']}" + (f" ({r['evidence']})" if r.get("evidence") else "")
                                         for r in m["requirements"]]} for m in doc.get("matches") or []],
           "market": doc.get("market"), "commute": doc.get("commute")}
    if a:
        out.update({k: a.get(k) for k in ("summary", "pros", "cons", "red_flags", "questions_for_agent",
                                          "application_message", "property", "costs")})
    print(json.dumps(out, ensure_ascii=False, indent=2))


def cmd_show(cfg, args):
    doc = _es(cfg).get_listing(args.listing_id)
    if not doc:
        raise ValueError(f"{args.listing_id} is not in the index")
    _print_listing(args.listing_id, doc)


def cmd_reanalyze(cfg, args):
    es = _es(cfg)
    _setup(cfg, es)
    radar = _radar(cfg, es, llm=_llm(cfg), embedder=_embedder(cfg))
    radar.fetcher = None  # use the stored text, don't open the pages again
    ids = es.all_ids(args.limit) if args.all else [args.listing_id] if args.listing_id else []
    if not ids:
        raise ValueError("give a listing id, or --all")
    for i, doc_id in enumerate(ids, 1):
        doc = radar.reanalyze(doc_id) or {}
        print(f"{i}/{len(ids)} {doc_id}: best match {doc.get('best_score', '?')}/100 {doc.get('best_verdict') or ''}")


def cmd_score(cfg, args):
    """What the rules alone find in a text (a file, the text itself, or stdin)."""
    source = " ".join(args.text)
    text = (Path(source).read_text(encoding="utf-8") if source and Path(source).is_file()
            else source or sys.stdin.read())
    print(json.dumps(rules.facts(text), ensure_ascii=False, indent=2))


def cmd_search(cfg, args):
    text = " ".join(args.query).strip()
    parsed = {"keywords": "", "kind": "any", "transaction": "any"}
    if text:
        llm = _llm(cfg)
        parsed = (llm.parse_query(text) if llm else None) or parse_nl_query(text)
    near = args.near or parsed.get("near")
    radius = args.radius or parsed.get("radius_km") or (30 if near else None)
    point = _geo(cfg).resolve_place(near) if near else None
    if near and not point:
        _warn(f"could not locate {near!r}, distance ignored")
    body = build_query(keywords=parsed.get("keywords") or "", size=args.limit, watch=args.watch,
                       min_space_m2=args.min_space or parsed.get("min_space_m2"),
                       max_price=args.max_price or parsed.get("max_price"),
                       verdicts=args.verdict or parsed.get("verdicts"), kind=args.kind or parsed.get("kind"),
                       near_point=point, radius_km=radius, days=args.days, include_rejected=args.all,
                       transaction=args.transaction or parsed.get("transaction"))
    es = _es(cfg)
    es.ensure_indices()
    result = es.search(body)
    hits = result.get("hits", {}).get("hits", [])
    if args.json:
        print(json.dumps(hits, ensure_ascii=False, indent=2))
        return
    total = result.get("hits", {}).get("total", {}).get("value", len(hits))
    shown = {k: v for k, v in parsed.items() if v and v != "any"}
    print(f"{total} listing(s)" + (f"  [understood: {json.dumps(shown, ensure_ascii=False)}]" if shown else ""))
    for hit in hits:
        print(format_hit(hit))


def cmd_alerts(cfg, args):
    for alert in _es(cfg).list_alerts():
        print(f"{alert['id']}: {alert.get('alert_name')} (priority {alert.get('priority')})")


def cmd_mark(cfg, args):
    Radar(cfg, _es(cfg), _notifier(cfg)).mark(args.listing_id, args.status, args.note or "")
    print(f"{args.listing_id} -> {args.status}" + (f" ({args.note})" if args.note else ""))


def cmd_test_notify(cfg, args):
    ok = _notifier(cfg).send("Cassiopeia test", "If you can read this, the alerts will reach you.", priority=3, tags=["house"])
    print("sent" if ok else "no ntfy topic or Telegram bot configured (message printed above)")


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(prog="cassiopeia", description=__doc__, allow_abbrev=False,
                                     formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--config", default=os.environ.get("CASSIOPEIA_CONFIG", "config.toml"))
    parser.add_argument("--version", action="version", version=__version__)
    sub = parser.add_subparsers(dest="cmd", required=True)
    for name in ("setup", "run", "once", "alerts", "test-notify", "watches"):
        sub.add_parser(name, allow_abbrev=False)
    p = sub.add_parser("market", allow_abbrev=False)
    p.add_argument("action", choices=["sync"])
    p = sub.add_parser("web", allow_abbrev=False)
    p.add_argument("--host")
    p.add_argument("--port", type=int)
    p = sub.add_parser("ask", allow_abbrev=False)
    p.add_argument("question", nargs="*")
    p.add_argument("--limit", type=int, default=8, help="listings given to Claude")
    p = sub.add_parser("add", allow_abbrev=False)
    p.add_argument("url")
    p.add_argument("--text", help="the listing text, when the page can't be read")
    p.add_argument("--text-file", help="file with the listing text, or - for stdin")
    p.add_argument("--title", default="")
    p = sub.add_parser("show", allow_abbrev=False)
    p.add_argument("listing_id")
    p = sub.add_parser("reanalyze", allow_abbrev=False)
    p.add_argument("listing_id", nargs="?")
    p.add_argument("--all", action="store_true")
    p.add_argument("--limit", type=int, default=500)
    p = sub.add_parser("score", allow_abbrev=False)
    p.add_argument("text", nargs="*", help="listing text or a file with it (default: stdin)")
    p = sub.add_parser("search", allow_abbrev=False)
    p.add_argument("query", nargs="*")
    p.add_argument("--watch", help="only listings checked for this watch, best first")
    p.add_argument("--transaction", choices=["buy", "rent"])
    p.add_argument("--min-space", type=float, help="largest room or space, m²")
    p.add_argument("--max-price", type=int)
    p.add_argument("--verdict", action="append", choices=["strong", "possible", "unlikely", "unknown"])
    p.add_argument("--kind", choices=["room", "convertible"])
    p.add_argument("--near", help="town or postcode")
    p.add_argument("--radius", type=float, help="km around --near")
    p.add_argument("--days", type=int, help="only listings first seen in the last N days")
    p.add_argument("--all", action="store_true", help="include listings marked rejected")
    p.add_argument("--limit", type=int, default=15)
    p.add_argument("--json", action="store_true")
    p = sub.add_parser("mark", allow_abbrev=False)
    p.add_argument("listing_id")
    p.add_argument("status", choices=STATUSES)
    p.add_argument("--note", help="why: Claude uses your notes when analysing the next listings")
    args = parser.parse_args(argv)

    explicit = args.config != "config.toml" or "CASSIOPEIA_CONFIG" in os.environ
    handlers = {"setup": cmd_setup, "run": cmd_run, "once": lambda c, a: cmd_run(c, a, once=True), "web": cmd_web,
                "watches": cmd_watches, "market": cmd_market, "ask": cmd_ask, "add": cmd_add, "show": cmd_show,
                "reanalyze": cmd_reanalyze, "score": cmd_score, "search": cmd_search, "alerts": cmd_alerts,
                "mark": cmd_mark, "test-notify": cmd_test_notify}
    try:
        cfg = load_config(args.config, required=explicit)
        handlers[args.cmd](cfg, args)
    except KeyboardInterrupt:
        return 130
    except (OSError, RuntimeError, ValueError) as e:  # unreachable index, bad config, network...
        print(f"error: {e}", file=sys.stderr)
        return 1
    return 0
