"""Utilitários compartilhados do pipeline: HTTP com cache em disco, limite de ritmo e retentativas."""
from __future__ import annotations

import hashlib
import json
import random
import re
import threading
import time
from pathlib import Path

import requests

ROOT = Path(__file__).resolve().parent
CACHE = ROOT / "cache"
DATA = ROOT.parent / "data"

UA = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36"
)


class Fetcher:
    """GET com cache em disco, pausa mínima entre pedidos por host e retentativas com backoff."""

    def __init__(self, name: str, min_interval: float, headers: dict | None = None):
        self.dir = CACHE / name
        self.dir.mkdir(parents=True, exist_ok=True)
        self.min_interval = min_interval
        self.session = requests.Session()
        self.session.headers.update({"User-Agent": UA, "Accept-Language": "pt-BR,pt;q=0.9,en;q=0.8"})
        if headers:
            self.session.headers.update(headers)
        self._lock = threading.Lock()
        self._last = 0.0
        self.hits = 0
        self.misses = 0

    def _path(self, url: str, ext: str) -> Path:
        slug = re.sub(r"[^A-Za-z0-9]+", "_", url.split("//", 1)[-1])[:120]
        digest = hashlib.sha1(url.encode()).hexdigest()[:10]
        return self.dir / f"{slug}_{digest}.{ext}"

    def _throttle(self):
        with self._lock:
            wait = self._last + self.min_interval - time.monotonic()
            if wait > 0:
                time.sleep(wait)
            self._last = time.monotonic()

    def get(self, url: str, *, as_json: bool, refresh: bool = False, tries: int = 5):
        path = self._path(url, "json" if as_json else "html")
        if path.exists() and not refresh:
            self.hits += 1
            raw = path.read_text(encoding="utf-8")
            if raw.startswith("__STATUS__"):
                return None  # 404 já conhecido
            return json.loads(raw) if as_json else raw
        self.misses += 1
        delay = 2.0
        for attempt in range(tries):
            self._throttle()
            try:
                r = self.session.get(url, timeout=40)
            except requests.RequestException as exc:  # rede instável: tenta de novo
                err = exc
                time.sleep(delay + random.random())
                delay *= 2
                continue
            if r.status_code == 200:
                path.write_text(r.text, encoding="utf-8")
                return r.json() if as_json else r.text
            if r.status_code == 404:
                path.write_text("__STATUS__404", encoding="utf-8")
                return None
            err = RuntimeError(f"HTTP {r.status_code} em {url}")
            if r.status_code in (403, 429, 500, 502, 503, 504):
                time.sleep(delay + random.random())
                delay *= 2
                continue
            raise err
        raise RuntimeError(f"Falhou após {tries} tentativas: {url} ({err})")


def save_json(obj, path: Path, *, compact: bool = True):
    path.parent.mkdir(parents=True, exist_ok=True)
    if compact:
        path.write_text(json.dumps(obj, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    else:
        path.write_text(json.dumps(obj, ensure_ascii=False, indent=1), encoding="utf-8")


def load_json(path: Path):
    return json.loads(path.read_text(encoding="utf-8"))
