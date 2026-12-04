# Scout Vasco 2027

Ferramenta interativa de mapeamento de jogadores para montar o elenco do Vasco da Gama em 2027.

| Arquivo | O que é |
|---|---|
| `Scout-Vasco-2027.html` | **A ferramenta em um arquivo só**, com a base embutida. Abra com duplo clique; funciona sem internet (só as fontes tipográficas vêm da web). |
| `index.html` + `data/scout.json` | A mesma página, lendo a base por `fetch` (versão publicada). |
| `app.html` | Modelo da página. O script de montagem injeta a base nele. |
| `pipeline/` | Coleta e montagem da base (Python). |

## Abas

- **Elenco**: prancheta por posição com a nota da função de cada atleta, contratos, empréstimos e as carências; tabela para marcar quem fica e quem sai.
- **Mapa de jogadores**: filtros (liga, posição, idade, minutos, valor, contrato, pé, nacionalidade), dispersão com eixos à escolha e tabela ordenável. Exporta CSV.
- **Radar**: até três jogadores, percentis por 90 minutos no estilo do Brasileirão em Dados; exporta PNG.
- **Similares**: perfis estatisticamente parecidos com um jogador de referência, com filtros de idade, valor e liga.
- **Alvos 2027**: ranking por função prioritária (volante / camisa 5, zagueiro, ponta finalizador, laterais) dentro do teto de valor, com gráfico custo × desempenho.
- **Montagem**: quem fica, quem sai e quem chega (da sua lista ★), com tamanho do elenco, idade média, estrangeiros e custo.
- **Método e fontes**: definições, pesos, fator de força das ligas e limites.

## Atualizar os dados

Requer acesso de rede a `api.sofascore.com`, `www.sofascore.com`, `www.transfermarkt.com.br` e `www.transfermarkt.com`.

```bash
cd scout-vasco/pipeline
pip install requests beautifulsoup4 lxml rapidfuzz unidecode
python3 discover.py paises          # confere IDs de ligas no SofaScore
python3 collect.py all              # baixa estatísticas, jogadores e elencos (com cache)
python3 build_dataset.py            # gera data/scout.json, index.html e Scout-Vasco-2027.html
```

Ligas e temporadas ficam em `pipeline/config.py`. As respostas brutas ficam em `pipeline/cache/` (fora do git).
