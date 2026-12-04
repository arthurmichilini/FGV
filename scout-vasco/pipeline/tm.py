"""Leitura das páginas públicas do Transfermarkt: clubes por liga e elencos (posição, contrato, valor)."""
from __future__ import annotations

import re
from datetime import date

from bs4 import BeautifulSoup

from common import Fetcher

BASE = "https://www.transfermarkt.com.br"


def parse_value(txt: str | None) -> int | None:
    """'1,50 mi. €' -> 1500000 ; '800 mil €' -> 800000 ; '-' -> None"""
    if not txt:
        return None
    t = txt.replace("\xa0", " ").strip().lower()
    m = re.search(r"([\d.,]+)\s*(mi|mil|bi|m|k)?", t)
    if not m or "€" not in t:
        return None
    num = float(m.group(1).replace(".", "").replace(",", "."))
    mult = {"mi": 1e6, "m": 1e6, "mil": 1e3, "k": 1e3, "bi": 1e9}.get(m.group(2) or "", 1)
    return int(round(num * mult))


def parse_date(txt: str | None) -> str | None:
    """'31/12/2026' ou 'dd/mm/aaaa (idade)' -> '2026-12-31'"""
    if not txt:
        return None
    m = re.search(r"(\d{2})/(\d{2})/(\d{4})", txt)
    if m:
        d, mo, y = m.groups()
        return f"{y}-{mo}-{d}"
    m = re.search(r"(\d{1,2})\.(\d{1,2})\.(\d{4})", txt)
    if m:
        d, mo, y = m.groups()
        return f"{y}-{int(mo):02d}-{int(d):02d}"
    return None


def parse_height(txt: str | None) -> int | None:
    if not txt:
        return None
    m = re.search(r"(\d),(\d{2})", txt)
    return int(m.group(1)) * 100 + int(m.group(2)) if m else None


class TM:
    def __init__(self, min_interval: float = 2.5):
        self.f = Fetcher("tm", min_interval, headers={"Accept": "text/html,application/xhtml+xml"})

    def soup(self, url: str) -> BeautifulSoup | None:
        html = self.f.get(url, as_json=False)
        return BeautifulSoup(html, "lxml") if html else None

    def league_clubs(self, code: str, season: int):
        """Clubes da liga numa temporada: [{'id','slug','name'}]."""
        url = f"{BASE}/x/startseite/wettbewerb/{code}/plus/?saison_id={season}"
        sp = self.soup(url)
        if sp is None:
            return [], None
        title = sp.select_one("h1")
        clubs, seen = [], set()
        table = sp.select_one("div#yw1 table.items") or sp.select_one("table.items")
        for a in (table.select("td.hauptlink a[href*='/startseite/verein/']") if table else []):
            m = re.search(r"/([^/]+)/startseite/verein/(\d+)", a["href"])
            if not m or m.group(2) in seen:
                continue
            seen.add(m.group(2))
            clubs.append({"id": int(m.group(2)), "slug": m.group(1), "name": a.get("title") or a.get_text(strip=True)})
        return clubs, (title.get_text(" ", strip=True) if title else None)

    def squad(self, slug: str, club_id: int, season: int):
        """Elenco detalhado de um clube numa temporada."""
        url = f"{BASE}/{slug}/kader/verein/{club_id}/saison_id/{season}/plus/1"
        sp = self.soup(url)
        if sp is None:
            return []
        table = sp.select_one("table.items")
        if table is None:
            return []
        heads = [th.get_text(" ", strip=True).lower() for th in table.select("thead th")]

        def col(name_parts):
            for i, h in enumerate(heads):
                if any(p in h for p in name_parts):
                    return i
            return None

        idx = {
            "nasc": col(["nasc", "idade"]),
            "altura": col(["altura"]),
            "pe": col(["pé"]),
            "desde": col(["no time desde", "desde"]),
            "antes": col(["antes"]),
            "contrato": col(["contrato"]),
            "valor": col(["valor"]),
        }
        out = []
        for tr in table.select("tbody > tr"):
            tds = tr.find_all("td", recursive=False)
            if len(tds) < 5:
                continue
            link = tr.select_one("td.hauptlink a[href*='/profil/spieler/']")
            if not link:
                continue
            pid = int(re.search(r"/spieler/(\d+)", link["href"]).group(1))
            inline_rows = tr.select("table.inline-table tr")
            pos = inline_rows[-1].get_text(" ", strip=True) if len(inline_rows) > 1 else None
            flags = [img.get("title") for img in tr.select("img.flaggenrahmen") if img.get("title")]
            loan = tr.select_one("a.hide-for-small[title*='mprest'], span.wechsel-kader-wappen a[title*='mprest']")
            loan_txt = None
            for el in tr.select("[title]"):
                t = el.get("title", "")
                if "mprestado" in t or "Leihe" in t or "loan" in t.lower():
                    loan_txt = t
                    break

            def cell(key):
                i = idx.get(key)
                return tds[i].get_text(" ", strip=True) if i is not None and i < len(tds) else None

            antes = None
            if idx.get("antes") is not None and idx["antes"] < len(tds):
                a = tds[idx["antes"]].select_one("a[title]")
                antes = a.get("title") if a else None
            out.append(
                {
                    "tm_id": pid,
                    "name": link.get_text(" ", strip=True),
                    "pos": pos,
                    "dob": parse_date(cell("nasc")),
                    "nat": flags[:2],
                    "height": parse_height(cell("altura")),
                    "foot": (cell("pe") or None),
                    "joined": parse_date(cell("desde")),
                    "from": antes,
                    "contract": parse_date(cell("contrato")),
                    "value": parse_value(cell("valor")),
                    "loan": loan_txt,
                }
            )
        return out


def age_on(dob: str | None, ref: date) -> float | None:
    if not dob:
        return None
    y, m, d = map(int, dob.split("-"))
    return round((ref - date(y, m, d)).days / 365.25, 1)
