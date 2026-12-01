"""Embeddings for search by meaning: Voyage AI (multilingual, default), or any
OpenAI-compatible endpoint, e.g. a free local model with Ollama
(provider "openai", base_url "http://ollama:11434/v1", model "bge-m3", dims 1024)."""
from __future__ import annotations

import json
import urllib.error
import urllib.request

VOYAGE_URL = "https://api.voyageai.com/v1/embeddings"


class EmbeddingError(RuntimeError):
    pass


class Embedder:
    def __init__(self, provider: str = "voyage", model: str = "voyage-4", api_key: str = "", base_url: str = "",
                 dims: int = 1024, timeout: float = 30, opener=None):
        if provider not in ("voyage", "openai"):
            raise ValueError(f"unknown embeddings provider {provider!r} (use 'voyage' or 'openai')")
        if provider == "voyage" and not api_key:
            raise ValueError("missing Voyage API key")
        if provider == "openai" and not base_url:
            raise ValueError("set [embeddings] base_url, e.g. http://ollama:11434/v1")
        self.provider, self.model, self.api_key = provider, model, api_key
        self.base_url, self.dims, self.timeout = base_url.rstrip("/"), dims, timeout
        self._open = opener or urllib.request.urlopen

    def embed(self, texts: list[str], kind: str = "document") -> list[list[float]]:
        """kind: 'document' when indexing, 'query' when searching."""
        texts = [(t or " ")[:30000] for t in texts]
        if self.provider == "voyage":
            url = VOYAGE_URL
            body = {"input": texts, "model": self.model, "input_type": kind, "output_dimension": self.dims}
        else:
            url = f"{self.base_url}/embeddings"
            body = {"model": self.model, "input": texts}
        headers = {"Content-Type": "application/json"}
        if self.api_key:
            headers["Authorization"] = f"Bearer {self.api_key}"
        req = urllib.request.Request(url, data=json.dumps(body).encode(), headers=headers, method="POST")
        try:
            with self._open(req, timeout=self.timeout) as resp:
                data = json.loads(resp.read())
        except urllib.error.HTTPError as e:
            raise EmbeddingError(f"HTTP {e.code}: {(e.read() or b'')[:200].decode('utf-8', 'replace')}") from None
        except (urllib.error.URLError, OSError, ValueError) as e:
            raise EmbeddingError(str(e)) from None
        rows = sorted(data.get("data") or [], key=lambda r: r.get("index", 0))
        vectors = [r.get("embedding") for r in rows]
        if len(vectors) != len(texts) or not all(vectors):
            raise EmbeddingError("unexpected response from the embeddings API")
        if any(len(v) != self.dims for v in vectors):
            raise EmbeddingError(f"the model returns {len(vectors[0])} dimensions, set [embeddings] dims accordingly")
        return vectors


def search_text(doc: dict) -> str:
    """What gets embedded for a listing: the facts, Claude's analysis, the description."""
    a = doc.get("analysis") or {}
    rent = doc.get("transaction") == "rent"
    parts = [doc.get("title", ""),
             " ".join(str(x) for x in ("location" if rent else "vente", doc.get("property_type"), doc.get("city"),
                                       doc.get("postcode")) if x)]
    if doc.get("price"):
        parts.append(f"loyer {doc['price']} € par mois" if rent else f"prix {doc['price']} €")
    if doc.get("largest_space_m2"):
        parts.append(f"plus grand espace : {doc.get('largest_space_label')} {doc['largest_space_m2']:g} m²")
    if a.get("summary"):
        parts.append(a["summary"])
    for key in ("pros", "cons", "red_flags"):
        if a.get(key):
            parts.append("; ".join(a[key]))
    for space in a.get("spaces") or []:
        size = f" {space['area_m2']:g} m²" if space.get("area_m2") else ""
        parts.append(f"{space.get('name', '')}{size}")
    parts.append((doc.get("description") or doc.get("snippet") or "")[:2500])
    return "\n".join(p for p in parts if p)
