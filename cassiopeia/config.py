"""Settings: config.toml for everything, environment variables for secrets."""
from __future__ import annotations

import os
import tomllib
from dataclasses import dataclass, field, fields
from pathlib import Path


@dataclass
class WatchCfg:
    """A saved search: filters the portals already understand, plus your
    requirements in plain words that Claude checks on every listing."""
    id: str
    name: str = ""
    transaction: str = "buy"                    # "buy" or "rent"
    types: list = field(default_factory=list)   # maison, appartement, loft, terrain... (empty = any)
    max_price: float = 0                        # euros; for rentals: per month, charges included
    min_surface_m2: float = 0
    min_rooms: int = 0
    postcode_prefixes: list = field(default_factory=list)
    center: str = ""                            # a town or postcode, used with radius_km
    radius_km: float = 0
    requirements: list = field(default_factory=list)  # plain words; prefix "nice:" for nice-to-haves
    min_score: int = 60                         # push from this match score (0-100)
    fit_object: dict = field(default_factory=dict)    # optional: {name, length_m, width_m, area_length_m, area_width_m}
    enabled: bool = True


@dataclass
class PlaceCfg:
    name: str
    address: str
    modes: list = field(default_factory=lambda: ["car"])  # "car", "walk"


@dataclass
class MeCfg:
    profile: str = ""            # who you are and what you like; used for analyses and rental applications
    language: str = "English"    # summaries and answers; questions for agents stay in French


@dataclass
class AlertsCfg:
    unknown_min_surface_m2: float = 160   # quiet push for big houses whose page could not be read (0 = off)
    price_drop: bool = True
    custom: list = field(default_factory=list)


@dataclass
class MarketCfg:
    dvf_departements: list = field(default_factory=list)  # e.g. ["44"]: sales prices for these départements
    dvf_years: list = field(default_factory=lambda: [2023, 2024, 2025])
    dvf_base_url: str = "https://files.data.gouv.fr/geo-dvf/latest/csv"
    rent_map: bool = True                                   # government "carte des loyers" for rentals
    rent_map_dataset: str = "693aa2feed1bf4da603faa49"


@dataclass
class MailboxCfg:
    enabled: bool = True
    host: str = "imap.gmail.com"
    port: int = 993
    user: str = ""
    password_env: str = "CASSIOPEIA_IMAP_PASSWORD"
    folder: str = "INBOX"
    first_run_days: int = 7


@dataclass
class FetchCfg:
    enabled: bool = True
    min_delay_s: float = 15
    timeout_s: float = 20
    user_agent: str = ""


@dataclass
class ESCfg:
    url: str = "http://localhost:9200"
    index_prefix: str = "cassiopeia"
    username: str = ""
    password_env: str = ""
    api_key_env: str = ""


@dataclass
class LLMCfg:
    enabled: bool = True
    api_key_env: str = "ANTHROPIC_API_KEY"
    model: str = "claude-haiku-5-5"          # reads every listing
    answer_model: str = "claude-sonnet-5-5"  # answers your questions (Ask)
    api_version: str = "2026-10-21"
    workspace_id: str = ""
    analyze: str = "matching"                # "matching": listings that pass a watch's filters; "all": every listing
    max_images: int = 4                      # photos sent with each listing, floor plans first (0 = text only)


@dataclass
class EmbeddingsCfg:
    enabled: bool = True
    provider: str = "voyage"                 # "voyage" or "openai" (any OpenAI-compatible API, e.g. Ollama)
    model: str = "voyage-4"
    base_url: str = ""
    api_key_env: str = "VOYAGE_API_KEY"
    dims: int = 1024


@dataclass
class NotifyCfg:
    ntfy_server: str = "https://ntfy.sh"
    ntfy_topic: str = ""
    ntfy_token_env: str = ""
    telegram_token_env: str = ""
    telegram_chat_id: str = ""


@dataclass
class WebCfg:
    host: str = "0.0.0.0"
    port: int = 8080
    token_env: str = "CASSIOPEIA_WEB_TOKEN"
    public_url: str = ""                     # e.g. "http://nas.local:8080": pushes then open the listing in Cassiopeia


@dataclass
class Config:
    watches: list = field(default_factory=list)   # [[watch]] in config.toml
    places: list = field(default_factory=list)    # [[place]]
    me: MeCfg = field(default_factory=MeCfg)
    alerts: AlertsCfg = field(default_factory=AlertsCfg)
    market: MarketCfg = field(default_factory=MarketCfg)
    mailbox: MailboxCfg = field(default_factory=MailboxCfg)
    fetch: FetchCfg = field(default_factory=FetchCfg)
    elasticsearch: ESCfg = field(default_factory=ESCfg)
    llm: LLMCfg = field(default_factory=LLMCfg)
    embeddings: EmbeddingsCfg = field(default_factory=EmbeddingsCfg)
    notify: NotifyCfg = field(default_factory=NotifyCfg)
    web: WebCfg = field(default_factory=WebCfg)
    poll_interval_s: int = 120
    data_dir: str = "data"
    portals: list = field(default_factory=list)

    def watch(self, watch_id: str):
        return next((w for w in self.watches if w.id == watch_id), None)


SECTIONS = {"me": MeCfg, "alerts": AlertsCfg, "market": MarketCfg, "mailbox": MailboxCfg, "fetch": FetchCfg,
            "elasticsearch": ESCfg, "llm": LLMCfg, "embeddings": EmbeddingsCfg, "notify": NotifyCfg, "web": WebCfg}
TOP_LEVEL = {"poll_interval_s", "data_dir", "portals"}


def secret(env_name: str) -> str:
    return os.environ.get(env_name, "").strip() if env_name else ""


def _build(cls, data: dict, where: str):
    unknown = sorted(set(data) - {f.name for f in fields(cls)})
    if unknown:
        raise ValueError(f"unknown setting(s) in {where}: {', '.join(unknown)}")
    return cls(**data)


def load_config(path: str | None = None, required: bool = False) -> Config:
    data: dict = {}
    if path and Path(path).is_file():
        with open(path, "rb") as fh:
            data = tomllib.load(fh)
    elif required:
        raise FileNotFoundError(f"config file not found: {path}")
    kwargs = {name: _build(cls, data.pop(name, None) or {}, f"[{name}]") for name, cls in SECTIONS.items()}
    kwargs["watches"] = [_build(WatchCfg, w, "[[watch]]") for w in data.pop("watch", [])]
    kwargs["places"] = [_build(PlaceCfg, p, "[[place]]") for p in data.pop("place", [])]
    unknown = sorted(set(data) - TOP_LEVEL)
    if unknown:
        raise ValueError(f"unknown setting(s): {', '.join(unknown)}")
    cfg = Config(**kwargs, **data)
    ids = [w.id for w in cfg.watches]
    if len(ids) != len(set(ids)):
        raise ValueError("each [[watch]] needs its own id")
    for w in cfg.watches:
        if w.transaction not in ("buy", "rent"):
            raise ValueError(f"watch {w.id}: transaction must be 'buy' or 'rent'")
    if os.environ.get("CASSIOPEIA_ES_URL"):
        cfg.elasticsearch.url = os.environ["CASSIOPEIA_ES_URL"]
    return cfg
