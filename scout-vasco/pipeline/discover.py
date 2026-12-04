"""Descobre IDs de ligas/temporadas no SofaScore e valida quais campos a tabela de estatísticas aceita.

Uso: python3 discover.py [paises|temporadas UT...|campos UT SEASON]
"""
from __future__ import annotations

import json
import sys

from sofa import CANDIDATE_FIELDS, Sofa

COUNTRIES = ["Brazil", "Argentina", "Uruguay", "Colombia", "Ecuador", "Paraguay", "Chile", "Portugal"]


def paises(s: Sofa):
    cats = {c["name"]: c for c in s.categories()}
    for name in COUNTRIES:
        c = cats.get(name)
        if not c:
            print("!! categoria não encontrada:", name)
            continue
        print(f"\n== {name} (category {c['id']})")
        for ut in s.unique_tournaments(c["id"])[:12]:
            print(f"   ut={ut['id']:<6} {ut['name']}")


def temporadas(s: Sofa, uts):
    for ut in uts:
        print(f"\n== ut {ut}")
        for se in s.seasons(int(ut))[:4]:
            print(f"   season={se['id']:<6} {se.get('name')} ({se.get('year')})")


def campos(s: Sofa, ut: int, season: int):
    ok, bad = [], []

    def probe(fields):
        path = (
            f"unique-tournament/{ut}/season/{season}/statistics?limit=5&offset=0"
            f"&order=-minutesPlayed&accumulation=total&fields={'%2C'.join(fields)}"
        )
        try:
            data = s.get(path)
            return data is not None and "results" in data, data
        except RuntimeError:
            return False, None

    good, data = probe(CANDIDATE_FIELDS)
    if good:
        ok = list(CANDIDATE_FIELDS)
    else:
        for fld in CANDIDATE_FIELDS:
            g, _ = probe(["minutesPlayed", fld])
            (ok if g else bad).append(fld)
        good, data = probe(ok)
    print("aceitos:", len(ok), "recusados:", bad)
    if data and data.get("results"):
        row = data["results"][0]
        present = [k for k in ok if k in row]
        missing = [k for k in ok if k not in row]
        print("presentes na resposta:", len(present))
        print("ausentes na resposta (aceitos mas não devolvidos):", missing)
        print(json.dumps(row, ensure_ascii=False)[:1500])


if __name__ == "__main__":
    s = Sofa()
    cmd = sys.argv[1] if len(sys.argv) > 1 else "paises"
    if cmd == "paises":
        paises(s)
    elif cmd == "temporadas":
        temporadas(s, sys.argv[2:])
    elif cmd == "campos":
        campos(s, int(sys.argv[2]), int(sys.argv[3]))
