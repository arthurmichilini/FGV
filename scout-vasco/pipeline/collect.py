"""Coleta bruta: SofaScore (estatísticas, jogadores, elenco do Vasco, classificação) e Transfermarkt (elencos).

Uso: python3 collect.py [sofa|players|tm|all]
Grava em data/raw/. Tudo passa pelo cache de pipeline/cache/, então rodar de novo é barato.
"""
from __future__ import annotations

import re
import sys
from collections import defaultdict

import config
from common import DATA, load_json, save_json
from sofa import CANDIDATE_FIELDS, Sofa
from tm import TM

RAW = DATA / "raw"
EXCLUDE = re.compile(r"women|femen|feminino|u\d\d|sub-?\d\d|reserve|reserva|cup|copa|supercopa|play-?off|youth|juvenil|torneo de verano", re.I)


def resolve(s: Sofa):
    cats = {c["name"]: c["id"] for c in s.categories()}
    plan = []
    for lg in config.LEAGUES:
        uts = lg.get("ut")
        if not uts:
            cid = cats[lg["country"]]
            uts = [
                u["id"] for u in s.unique_tournaments(cid)
                if any(k.lower() in u["name"].lower() for k in lg["pick"]) and not EXCLUDE.search(u["name"])
            ]
        chosen = []
        for ut in uts:
            for se in s.seasons(ut):
                label = f"{se.get('name', '')} {se.get('year', '')}"
                if lg["season"] in label:
                    chosen.append({"ut": ut, "season": se["id"], "label": se.get("name") or se.get("year")})
                    break
        if not chosen:
            print(f"!! {lg['key']}: nenhuma temporada '{lg['season']}' em {uts}")
        # Em ligas com Apertura/Clausura como torneios separados há vários ut; o primeiro grupo do país é a elite.
        plan.append({**lg, "parts": chosen})
        print(f"{lg['key']}: " + "; ".join(f"ut {c['ut']} / season {c['season']} ({c['label']})" for c in chosen))
    save_json(plan, RAW / "plan.json", compact=False)
    return plan


def fetch_stats(s: Sofa, plan):
    fields = config.SOFA_FIELDS or CANDIDATE_FIELDS
    for lg in plan:
        for part in lg["parts"]:
            out = RAW / f"stats_{lg['key']}_{part['ut']}_{part['season']}.json"
            try:
                rows = s.league_stats(part["ut"], part["season"], fields)
            except RuntimeError:
                rows = None
            if not rows:  # a API recusou a lista inteira: busca em blocos e junta por jogador+clube
                merged = {}
                for i in range(0, len(fields), 12):
                    chunk = ["minutesPlayed"] + [f for f in fields[i:i + 12] if f != "minutesPlayed"]
                    for r in s.league_stats(part["ut"], part["season"], chunk):
                        k = (r["player"]["id"], r["team"]["id"])
                        merged.setdefault(k, {"player": r["player"], "team": r["team"]}).update(
                            {kk: vv for kk, vv in r.items() if kk not in ("player", "team")})
                rows = list(merged.values())
            save_json(rows, out)
            print(f"{lg['key']} {part['label']}: {len(rows)} linhas")


def fetch_players(s: Sofa, plan):
    ids, teams = set(), {}
    for lg in plan:
        for part in lg["parts"]:
            for r in load_json(RAW / f"stats_{lg['key']}_{part['ut']}_{part['season']}.json"):
                if (r.get("minutesPlayed") or 0) > 0:
                    ids.add(r["player"]["id"])
                teams[r["team"]["id"]] = r["team"]
    vasco = next((t for t in teams.values() if t.get("name") == config.VASCO_SOFA_NAME), None)
    squad = s.team_players(vasco["id"]) if vasco else {}
    for it in squad.get("players", []):
        ids.add(it["player"]["id"])
    print(f"detalhes de {len(ids)} jogadores…")
    ids = sorted(ids)
    det = s.many(s.player, ids, workers=4)
    save_json({str(i): d for i, d in zip(ids, det) if d}, RAW / "players.json")
    save_json(teams, RAW / "teams.json")
    save_json({"team": vasco, "squad": squad}, RAW / "vasco.json")
    bra1 = next(lg for lg in plan if lg["key"] == "BRA1")["parts"][0]
    save_json(s.standings(bra1["ut"], bra1["season"]), RAW / "standings_BRA1.json")
    print("ok: jogadores, clubes, elenco do Vasco e classificação")


def fetch_tm():
    tm = TM()
    out = defaultdict(list)
    for lg in config.LEAGUES:
        code, season = lg["tm"]
        clubs, title = tm.league_clubs(code, season)
        print(f"TM {lg['key']} ({title}): {len(clubs)} clubes")
        for c in clubs:
            for pl in tm.squad(c["slug"], c["id"], season):
                pl["club"] = c["name"]
                pl["club_id"] = c["id"]
                out[lg["key"]].append(pl)
    slug, cid = config.VASCO_TM
    out["VASCO_NOW"] = tm.squad(slug, cid, 2026) or tm.squad(slug, cid, 2025)
    save_json(out, RAW / "tm.json")
    print("TM:", {k: len(v) for k, v in out.items()})


if __name__ == "__main__":
    what = sys.argv[1] if len(sys.argv) > 1 else "all"
    s = Sofa()
    if what in ("sofa", "all"):
        plan = resolve(s)
        fetch_stats(s, plan)
    if what in ("players", "all"):
        fetch_players(s, load_json(RAW / "plan.json"))
    if what in ("tm", "all"):
        fetch_tm()
