"""Ligas, temporadas e códigos usados na coleta.

ut: IDs de "unique tournament" no SofaScore (None = descobrir pelo nome dentro do país).
season: texto que identifica a temporada no nome/ano do SofaScore.
tm: (código da liga no Transfermarkt, saison_id). Para ligas de ano civil o Transfermarkt usa o ano anterior
    (Brasileirão 2026 = saison_id 2025); para Portugal 2025/26 = 2025.
"""

REF_DATE = "2026-12-04"
UPDATED_LABEL = "04/12/2026"

LEAGUES = [
    dict(key="BRA1", name="Brasileirão Série A", short="Série A", country="Brazil", ut=[325], season="2026", tm=("BRA1", 2025)),
    dict(key="BRA2", name="Brasileirão Série B", short="Série B", country="Brazil", ut=[390], season="2026", tm=("BRA2", 2025)),
    dict(key="ARG", name="Liga Profesional (Argentina)", short="Argentina", country="Argentina", ut=None, pick=["Liga Profesional"], season="2026", tm=("AR1N", 2025)),
    dict(key="URU", name="Primera División (Uruguai)", short="Uruguai", country="Uruguay", ut=None, pick=["Primera División", "Liga AUF"], season="2026", tm=("URU1", 2025)),
    dict(key="COL", name="Primera A (Colômbia)", short="Colômbia", country="Colombia", ut=None, pick=["Primera A"], season="2026", tm=("COLP", 2025)),
    dict(key="ECU", name="LigaPro Serie A (Equador)", short="Equador", country="Ecuador", ut=None, pick=["LigaPro", "Serie A"], season="2026", tm=("EC1N", 2025)),
    dict(key="PAR", name="Primera División (Paraguai)", short="Paraguai", country="Paraguay", ut=None, pick=["Primera División", "Division Profesional"], season="2026", tm=("PR1C", 2025)),
    dict(key="CHI", name="Primera División (Chile)", short="Chile", country="Chile", ut=None, pick=["Primera División", "Liga de Primera"], season="2026", tm=("CLPD", 2025)),
    dict(key="POR", name="Liga Portugal", short="Portugal", country="Portugal", ut=[238], season="25/26", tm=("PO1", 2025)),
]

VASCO_SOFA_NAME = "Vasco da Gama"
VASCO_TM = ("cr-vasco-da-gama", 978)

# Campos aceitos pela tabela de estatísticas (preenchido por discover.py campos; se vazio usa CANDIDATE_FIELDS).
SOFA_FIELDS: list[str] = []
