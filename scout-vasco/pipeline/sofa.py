"""Cliente da API pública do SofaScore (somente leitura, com cache em disco)."""
from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor

from common import Fetcher

BASES = ["https://api.sofascore.com/api/v1", "https://www.sofascore.com/api/v1"]

# Campos pedidos à tabela de estatísticas da liga (endpoint usado pela própria página do SofaScore).
# A lista é validada em discover.py: campos que a API recusa são retirados em config.SOFA_FIELDS.
CANDIDATE_FIELDS = [
    # resumo
    "rating", "minutesPlayed", "appearances", "matchesStarted", "goals", "assists",
    "expectedGoals", "expectedAssists",
    # ataque
    "totalShots", "shotsOnTarget", "bigChancesMissed", "goalConversionPercentage",
    "successfulDribbles", "successfulDribblesPercentage", "penaltyGoals", "penaltiesTaken",
    "headedGoals", "goalsFromOutsideTheBox", "hitWoodwork", "offsides", "wasFouled",
    "dispossessed", "possessionLost", "touches",
    # passe
    "accuratePasses", "totalPasses", "accuratePassesPercentage", "keyPasses", "bigChancesCreated",
    "accurateFinalThirdPasses", "accurateOppositionHalfPasses", "accurateLongBalls",
    "accurateLongBallsPercentage", "totalLongBalls", "accurateCrosses", "accurateCrossesPercentage",
    "totalCross", "passToAssist",
    # defesa e duelos
    "tackles", "tacklesWon", "tacklesWonPercentage", "interceptions", "clearances", "ballRecovery",
    "dribbledPast", "errorLeadToGoal", "errorLeadToShot", "outfielderBlocks", "possessionWonAttThird",
    "penaltyConceded", "fouls", "yellowCards", "redCards", "totalDuelsWon", "totalDuelsWonPercentage",
    "groundDuelsWon", "groundDuelsWonPercentage", "aerialDuelsWon", "aerialDuelsWonPercentage",
    "duelLost", "aerialLost",
    # goleiro
    "saves", "savedShotsFromInsideTheBox", "goalsConceded", "cleanSheet", "highClaims", "punches",
    "runsOut", "successfulRunsOut", "penaltyFaced", "penaltySave", "goalsPrevented",
    "crossesNotClaimed",
]


class Sofa:
    def __init__(self, min_interval: float = 0.35):
        self.f = Fetcher(
            "sofa",
            min_interval,
            headers={
                "Accept": "application/json, text/plain, */*",
                "Referer": "https://www.sofascore.com/",
                "Origin": "https://www.sofascore.com",
            },
        )
        self.base = BASES[0]

    def get(self, path: str, refresh: bool = False):
        last = None
        for base in [self.base] + [b for b in BASES if b != self.base]:
            try:
                data = self.f.get(f"{base}/{path.lstrip('/')}", as_json=True, refresh=refresh)
                self.base = base
                return data
            except RuntimeError as exc:
                last = exc
        raise last

    # ---- descoberta -------------------------------------------------------------------------
    def categories(self):
        return self.get("sport/football/categories")["categories"]

    def unique_tournaments(self, category_id: int):
        data = self.get(f"category/{category_id}/unique-tournaments") or {}
        out = []
        for grp in data.get("groups", []):
            out.extend(grp.get("uniqueTournaments", []))
        return out

    def seasons(self, ut: int):
        return (self.get(f"unique-tournament/{ut}/seasons") or {}).get("seasons", [])

    def team_search(self, q: str):
        return (self.get(f"search/teams?q={q}") or {}).get("results", [])

    # ---- estatísticas -----------------------------------------------------------------------
    def league_stats(self, ut: int, season: int, fields: list[str], refresh: bool = False):
        """Todas as linhas (jogador x clube) da tabela de estatísticas da liga, totais da temporada."""
        rows, offset = [], 0
        fstr = "%2C".join(fields)
        while True:
            path = (
                f"unique-tournament/{ut}/season/{season}/statistics?limit=100&offset={offset}"
                f"&order=-minutesPlayed&accumulation=total&fields={fstr}"
                f"&filters=position.in.G~D~M~F"
            )
            data = self.get(path, refresh=refresh) or {}
            rows.extend(data.get("results", []))
            pages = data.get("pages", 0)
            page = data.get("page", 1)
            if not data.get("results") or page >= pages:
                break
            offset += 100
        return rows

    def player_overall(self, pid: int, ut: int, season: int):
        return self.get(f"player/{pid}/unique-tournament/{ut}/season/{season}/statistics/overall")

    def player(self, pid: int):
        data = self.get(f"player/{pid}") or {}
        return data.get("player")

    def characteristics(self, pid: int):
        return self.get(f"player/{pid}/characteristics") or {}

    def team_players(self, tid: int):
        return self.get(f"team/{tid}/players") or {}

    def standings(self, ut: int, season: int):
        return self.get(f"unique-tournament/{ut}/season/{season}/standings/total") or {}

    def many(self, fn, items, workers: int = 4):
        with ThreadPoolExecutor(max_workers=workers) as ex:
            return list(ex.map(fn, items))
