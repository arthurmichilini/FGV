"""Junta SofaScore + Transfermarkt numa base compacta e gera os HTMLs.

Saídas:
  data/scout.json              base usada pela página publicada (carregada por fetch)
  index.html                   página que busca data/scout.json
  Scout-Vasco-2027.html        arquivo único com a base embutida (abre com duplo clique, sem internet)
"""
from __future__ import annotations

import json
import re
import statistics
from collections import defaultdict
from datetime import date, datetime, timezone
from pathlib import Path

from rapidfuzz import fuzz
from unidecode import unidecode

import config
from common import DATA, load_json, save_json

RAW = DATA / "raw"
ROOT = DATA.parent

COUNT_FIELDS = [
    "minutesPlayed", "appearances", "matchesStarted", "goals", "assists", "expectedGoals", "expectedAssists",
    "totalShots", "shotsOnTarget", "bigChancesMissed", "successfulDribbles", "penaltyGoals", "penaltiesTaken",
    "headedGoals", "goalsFromOutsideTheBox", "hitWoodwork", "offsides", "wasFouled", "dispossessed",
    "possessionLost", "touches", "accuratePasses", "totalPasses", "keyPasses", "bigChancesCreated",
    "accurateFinalThirdPasses", "accurateOppositionHalfPasses", "accurateLongBalls", "totalLongBalls",
    "accurateCrosses", "totalCross", "passToAssist", "tackles", "tacklesWon", "interceptions", "clearances",
    "ballRecovery", "dribbledPast", "errorLeadToGoal", "errorLeadToShot", "outfielderBlocks",
    "possessionWonAttThird", "penaltyConceded", "fouls", "yellowCards", "redCards", "totalDuelsWon",
    "groundDuelsWon", "aerialDuelsWon", "duelLost", "aerialLost", "saves", "savedShotsFromInsideTheBox",
    "goalsConceded", "cleanSheet", "highClaims", "punches", "runsOut", "successfulRunsOut", "penaltyFaced",
    "penaltySave", "goalsPrevented", "crossesNotClaimed",
]
# porcentagens que só podem ser refeitas pela tentativa implícita (feitos / pct)
PCT_FROM = {
    "successfulDribblesPercentage": "successfulDribbles",
    "groundDuelsWonPercentage": "groundDuelsWon",
    "accurateCrossesPercentage": "accurateCrosses",
    "accurateLongBallsPercentage": "accurateLongBalls",
    "accuratePassesPercentage": "accuratePasses",
    "aerialDuelsWonPercentage": "aerialDuelsWon",
    "totalDuelsWonPercentage": "totalDuelsWon",
    "tacklesWonPercentage": "tacklesWon",
}
FLOAT_FIELDS = {"expectedGoals", "expectedAssists", "goalsPrevented"}

TM_POS = {
    "goleiro": "GOL", "goalkeeper": "GOL", "zagueiro": "ZAG", "centre-back": "ZAG", "lateral dir.": "LD",
    "right-back": "LD", "lateral esq.": "LE", "left-back": "LE", "volante": "VOL", "defensive midfield": "VOL",
    "meia central": "MC", "central midfield": "MC", "meia ofensivo": "MEI", "attacking midfield": "MEI",
    "meia direita": "MD", "right midfield": "MD", "meia esquerda": "ME", "left midfield": "ME",
    "ponta direita": "PD", "right winger": "PD", "ponta esquerda": "PE", "left winger": "PE",
    "seg. atacante": "SA", "segundo atacante": "SA", "second striker": "SA", "centroavante": "CA",
    "centre-forward": "CA",
}
SOFA_POS = {"GK": "GOL", "DC": "ZAG", "DR": "LD", "DL": "LE", "DM": "VOL", "MC": "MC", "AM": "MEI", "MR": "MD",
            "ML": "ME", "RW": "PD", "LW": "PE", "ST": "CA", "CF": "CA"}
FOOT = {"right": "D", "left": "E", "both": "A", "direito": "D", "esquerdo": "E", "ambidestro": "A"}


def nm(s: str) -> str:
    return re.sub(r"[^a-z ]", " ", unidecode(s or "").lower()).strip()


def ts_date(ts):
    if ts is None:
        return None
    return datetime.fromtimestamp(ts, tz=timezone.utc).date().isoformat()


def aggregate(parts: list[dict]) -> dict:
    """Soma várias linhas (Apertura/Clausura, dois clubes) refazendo as porcentagens."""
    if len(parts) == 1:
        return dict(parts[0])
    out = {}
    for f in COUNT_FIELDS:
        vals = [p.get(f) for p in parts if p.get(f) is not None]
        if vals:
            out[f] = round(sum(vals), 3) if f in FLOAT_FIELDS else sum(vals)
    for pf, made in PCT_FROM.items():
        att = 0.0
        ok = False
        for p in parts:
            pct, m = p.get(pf), p.get(made)
            if pct and m is not None:
                att += m * 100 / pct
                ok = True
            elif m:  # feitos sem porcentagem: não dá para refazer com segurança
                ok = False
                break
        if ok and att > 0:
            out[pf] = round(100 * out.get(made, 0) / att, 1)
    mins = [(p.get("rating"), p.get("minutesPlayed") or 0) for p in parts if p.get("rating")]
    if mins and sum(m for _, m in mins):
        out["rating"] = round(sum(r * m for r, m in mins) / sum(m for _, m in mins), 2)
    return out


def infer_pos(letter: str | None, st: dict, foot: str | None) -> str | None:
    mp = st.get("minutesPlayed") or 0
    if letter == "G":
        return "GOL"
    if not mp:
        return {"D": "ZAG", "M": "VOL", "F": "CA"}.get(letter or "")
    p90 = lambda k: (st.get(k) or 0) * 90 / mp
    if letter == "D":
        wide = p90("accurateCrosses") + 0.5 * p90("keyPasses") + p90("successfulDribbles")
        return ("LE" if foot == "E" else "LD") if wide > 0.9 and p90("clearances") < 3.5 else "ZAG"
    if letter == "M":
        return "VOL" if p90("tackles") + p90("interceptions") > p90("keyPasses") + p90("successfulDribbles") else "MEI"
    if letter == "F":
        return "CA" if p90("aerialDuelsWon") > p90("successfulDribbles") else "PD"
    return None


def main():
    plan = load_json(RAW / "plan.json")
    players = load_json(RAW / "players.json")
    teams_raw = load_json(RAW / "teams.json")
    vasco = load_json(RAW / "vasco.json")
    tm = load_json(RAW / "tm.json") if (RAW / "tm.json").exists() else {}
    notes = load_json(DATA / "notes.json") if (DATA / "notes.json").exists() else {}
    ref = date.fromisoformat(config.REF_DATE)

    # ---------- estatísticas por (jogador, liga) ----------
    rows_by = defaultdict(list)
    team_mins = defaultdict(lambda: defaultdict(int))
    team_league = {}
    for lg in plan:
        for part in lg["parts"]:
            for r in load_json(RAW / f"stats_{lg['key']}_{part['ut']}_{part['season']}.json"):
                pid, tid = r["player"]["id"], r["team"]["id"]
                rows_by[(pid, lg["key"])].append(r)
                team_mins[(pid, lg["key"])][tid] += r.get("minutesPlayed") or 0
                team_league.setdefault(tid, lg["key"])

    # ---------- Transfermarkt ----------
    tm_all = [dict(e, lg=k) for k, lst in tm.items() if k != "VASCO_NOW" for e in lst]
    tm_now = {e["tm_id"]: e for e in tm.get("VASCO_NOW", [])}
    by_dob = defaultdict(list)
    for e in tm_all + list(tm_now.values()):
        if e.get("dob"):
            by_dob[e["dob"]].append(e)

    def tm_match(name, dob, team_name):
        best, bs = None, 0
        for e in by_dob.get(dob, []) if dob else []:
            s = fuzz.token_set_ratio(nm(name), nm(e["name"]))
            s += 8 if team_name and fuzz.partial_ratio(nm(team_name), nm(e.get("club", ""))) > 80 else 0
            if s > bs:
                best, bs = e, s
        if best and bs >= 70:
            return best
        if not dob and team_name:  # sem data de nascimento: só nome + clube, com régua alta
            for e in tm_all:
                if fuzz.partial_ratio(nm(team_name), nm(e.get("club", ""))) > 85 and fuzz.token_set_ratio(nm(name), nm(e["name"])) >= 92:
                    return e
        return None

    vasco_tid = (vasco.get("team") or {}).get("id")
    squad_ids = [it["player"]["id"] for it in (vasco.get("squad") or {}).get("players", [])]
    for pid in squad_ids:  # elenco atual sem minutos na temporada ainda entra na base
        if not any(k[0] == pid for k in rows_by):
            rows_by[(pid, "BRA1")].append({"player": {"id": pid}, "team": {"id": vasco_tid}, "minutesPlayed": 0})
            team_mins[(pid, "BRA1")][vasco_tid] += 0

    stat_fields = COUNT_FIELDS + list(PCT_FROM) + ["goalConversionPercentage"]
    stat_fields = [f for f in dict.fromkeys(stat_fields) if f not in ("minutesPlayed", "appearances", "matchesStarted")]
    cols = ["id", "n", "sl", "t", "lg", "pd", "pinf", "dob", "nat", "br", "h", "ft", "ct", "v", "vs", "ln", "lnEnd", "tm", "mp", "ap", "st", "r"]
    out_rows, matched, inferred = [], 0, 0
    for (pid, lgk), parts in rows_by.items():
        st = aggregate(parts)
        tid = max(team_mins[(pid, lgk)].items(), key=lambda kv: kv[1])[0]
        d = players.get(str(pid)) or {}
        name = d.get("name") or parts[0]["player"].get("name") or "?"
        dob = ts_date(d.get("dateOfBirthTimestamp"))
        team_name = (teams_raw.get(str(tid)) or {}).get("name")
        e = tm_now.get(next((k for k, v in tm_now.items() if v.get("dob") == dob and fuzz.token_set_ratio(nm(name), nm(v["name"])) >= 70), -1)) if tid == vasco_tid else None
        e = e or tm_match(name, dob, team_name)
        foot = FOOT.get((d.get("preferredFoot") or "").lower()) or FOOT.get(((e or {}).get("foot") or "").lower())
        pd = TM_POS.get(((e or {}).get("pos") or "").lower())
        pinf = 0
        if not pd:
            det = d.get("positionsDetailed") or []
            pd = SOFA_POS.get(det[0]) if det else None
        if not pd:
            pd = infer_pos(d.get("position") or parts[0]["player"].get("position"), st, foot)
            pinf = 1
            inferred += 1
        if e:
            matched += 1
        nat = ((e or {}).get("nat") or [None])[0] or (d.get("country") or {}).get("name")
        nats = [x for x in ((e or {}).get("nat") or [])] + [(d.get("country") or {}).get("name") or ""]
        br = 1 if any(x in ("Brasil", "Brazil") for x in nats) else 0
        mv_tm = (e or {}).get("value")
        mv_ss = (d.get("proposedMarketValueRaw") or {}).get("value") or d.get("proposedMarketValue")
        loan = (e or {}).get("loan")
        ln_end = None
        if loan:
            m = re.search(r"(\d{2})/(\d{2})/(\d{4})", loan)
            ln_end = f"{m.group(3)}-{m.group(2)}-{m.group(1)}" if m else None
        row = [
            pid, name, d.get("slug"), tid, lgk, pd, pinf, dob or (e or {}).get("dob"), nat, br,
            d.get("height") or (e or {}).get("height"), foot,
            (e or {}).get("contract") or ts_date(d.get("contractUntilTimestamp")),
            mv_tm if mv_tm is not None else mv_ss, "T" if mv_tm is not None else ("S" if mv_ss else None),
            loan, ln_end, (e or {}).get("tm_id"),
            st.get("minutesPlayed") or 0, st.get("appearances"), st.get("matchesStarted"), st.get("rating"),
        ]
        row += [st.get(f) for f in stat_fields]
        out_rows.append(row)

    # ---------- fator de força da liga (mediana do valor dos elencos no Transfermarkt) ----------
    club_vals = defaultdict(lambda: defaultdict(int))
    for e in tm_all:
        if e.get("value"):
            club_vals[e["lg"]][e["club_id"]] += e["value"]
    med = {k: statistics.median(v.values()) for k, v in club_vals.items() if v}
    base = med.get("BRA1")
    leagues = []
    for lg in plan:
        f = 1.0
        if base and med.get(lg["key"]):
            f = max(0.7, min(1.05, (med[lg["key"]] / base) ** 0.15))
        leagues.append({
            "key": lg["key"], "name": lg["name"], "short": lg["short"],
            "season": " + ".join(dict.fromkeys(str(p["label"]) for p in lg["parts"])),
            "factor": round(f, 3), "medianClub": med.get(lg["key"]), "clubs": len(club_vals.get(lg["key"], {})),
        })

    teams = []
    for tid, t in teams_raw.items():
        teams.append([int(tid), t.get("name"), t.get("shortName") or t.get("name"), team_league.get(int(tid))])

    standing = None
    for grp in (load_json(RAW / "standings_BRA1.json") or {}).get("standings", []):
        for r in grp.get("rows", []):
            if r["team"]["id"] == vasco_tid:
                standing = {"pos": r.get("position"), "pts": r.get("points"), "w": r.get("wins"), "d": r.get("draws"),
                            "l": r.get("losses"), "gf": r.get("scoresFor"), "ga": r.get("scoresAgainst")}

    meta = {
        "updated": config.REF_DATE,
        "updatedLabel": config.UPDATED_LABEL,
        "sources": [
            {"name": "SofaScore", "what": "estatísticas da temporada por jogador (totais da liga), nota média, posição, idade, altura, pé e elenco atual do Vasco; classificação da Série A.", "url": "https://www.sofascore.com"},
            {"name": "Transfermarkt", "what": "posição detalhada, valor de mercado, fim de contrato e empréstimos, pelas páginas de elenco de cada clube.", "url": "https://www.transfermarkt.com.br"},
        ],
        "factorNote": (
            "Para comparar ligas diferentes, a nota da função pode ser multiplicada por um fator: "
            "(mediana do valor de mercado dos elencos da liga ÷ mediana da Série A) elevado a 0,15, limitado entre 0,70 e 1,05. "
            "É um atalho transparente, não uma medida oficial de nível: ligue ou desligue na aba Alvos."
        ),
        "inferNote": f"{inferred} jogadores sem posição detalhada tiveram a posição inferida pelo perfil estatístico (marcados como “inferida”)",
        "caveats": [
            "Estatísticas por 90 minutos dependem do estilo do time: volantes de equipes que defendem muito acumulam desarmes; atacantes de times dominantes, finalizações.",
            "Percentis contra a própria liga não dizem que ligas valem o mesmo; use o fator de força da liga e veja o jogador em vídeo antes de decidir.",
            "Valores de mercado são estimativas do Transfermarkt (ou do SofaScore quando não houve correspondência) e não preços de transferência.",
            "xG e xA são os modelos do SofaScore; podem diferir de Opta, StatsBomb ou Wyscout.",
            "Ligas com Apertura e Clausura foram somadas; porcentagens foram refeitas a partir das tentativas.",
            "Correspondência SofaScore × Transfermarkt por nome e data de nascimento: confira o link do jogador em casos duvidosos.",
        ],
        "tmMatched": matched,
        "rows": len(out_rows),
    }
    ds = {
        "meta": meta, "leagues": leagues, "teams": teams,
        "vasco": {"teamId": vasco_tid, "squad": squad_ids, "standing": standing},
        "cols": cols, "statFields": stat_fields, "rows": out_rows, "notes": notes,
    }
    save_json(ds, DATA / "scout.json")
    tpl = (ROOT / "app.html").read_text(encoding="utf-8")
    (ROOT / "index.html").write_text(tpl.replace("__DATASET__", ""), encoding="utf-8")
    inline = json.dumps(ds, ensure_ascii=False, separators=(",", ":")).replace("<", "\\u003c")
    (ROOT / "Scout-Vasco-2027.html").write_text(tpl.replace("__DATASET__", inline), encoding="utf-8")
    size = (DATA / "scout.json").stat().st_size / 1e6
    print(f"{len(out_rows)} linhas · TM casados {matched} · posições inferidas {inferred} · {size:.1f} MB")
    print("ligas:", [(l["key"], l["factor"], l["clubs"]) for l in leagues])


if __name__ == "__main__":
    main()
