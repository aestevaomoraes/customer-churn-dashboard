# Dashboard de Churn de Clientes

[![Testes](https://github.com/aestevaomoraes/customer-churn-dashboard/actions/workflows/tests.yml/badge.svg)](https://github.com/aestevaomoraes/customer-churn-dashboard/actions/workflows/tests.yml)

**[Abrir o dashboard publicado](https://aestevaomoraes.github.io/customer-churn-dashboard/)**

Dashboard interativo que mostra quem cancela, em que perfil e quanto da receita mensal se perde com os cancelamentos. Tem sete filtros combináveis, funciona no celular e oferece tema claro e escuro.

## Objetivo

Analisar o dataset do desafio *Predict Customer Churn* ([Kaggle Playground Series S6E3](https://www.kaggle.com/competitions/playground-series-s6e3)), com 594.194 clientes na base de treino, aplicando na prática a metodologia de **Engenharia de Harness**: preparar o ambiente em que um agente de IA trabalha, com regras, travas e verificações, em vez de depender só de bons prompts.

## Principais achados

- **O risco se concentra no início:** a taxa de churn cai de **54,35%** nos primeiros 6 meses para **5,27%** após 48 meses.
- **A perda de receita é maior que a de clientes:** os **22,52%** que cancelaram respondiam por **27,90%** da receita mensal, cerca de US$ 10,92 milhões de US$ 39,14 milhões.
- **O contrato mensal é o mais exposto:** 42,05% de churn, contra 1,00% no contrato de dois anos.

> Os valores monetários estão em dólar (US$) por suposição, pois o dataset original não especifica a moeda. Os achados descrevem associações, não causas.

## Engenharia de Harness na prática

| Camada | Como foi aplicada |
|---|---|
| **Regras e memória** | Um `AGENTS.md` enxuto é a fonte única da verdade, e o `CLAUDE.md` só aponta para ele. Isso permitiu passar o projeto do Google Antigravity para o Claude Code sem reescrever o contexto. |
| **Travas determinísticas** | Workspace isolado para o projeto, `.gitignore` bloqueando os CSVs brutos e commits com e-mail `noreply`. |
| **Pipeline e verificação** | O `build_data.py` compacta cerca de 80 MB em 41 KB, com totais e filtros conferidos contra o CSV original. A cada push, o GitHub Actions testa a página no navegador: 1.440 combinações de filtros, de 320 a 1280 px, nos dois temas e sem erros de console. |
| **Humano *on the loop*** | A direção veio de revisões humanas durante o processo (*steering loop*): deploy só via GitHub Pages, troca de "Receita em risco" por "Receita perdida" e botão manual de tema claro/escuro. |

## Estrutura de pastas

```
├── AGENTS.md              # regras do projeto (fonte única da verdade)
├── CLAUDE.md              # aponta para o AGENTS.md
├── data/
│   ├── raw/               # CSVs do Kaggle (não versionados)
│   └── processed/         # dados agregados
├── docs/                  # site publicado no GitHub Pages
│   ├── index.html
│   └── data/churn.json
├── scripts/
│   ├── inspect_data.py    # inspeção dos dados brutos
│   └── build_data.py      # gera o churn.json
├── tests/                 # testes dos dados e do dashboard
└── .github/workflows/     # testes automáticos a cada push
```

## Como rodar localmente

Requer apenas Python 3.10 ou superior, sem instalar pacotes. Na raiz do projeto:

```
python -m http.server 8000 --directory docs
```

Depois, acesse <http://localhost:8000>.

Para gerar os dados de novo, baixe `train.csv` e `test.csv` do Kaggle para `data/raw/` e rode:

```
python scripts/inspect_data.py
python scripts/build_data.py
```

## Testes

```
python -m unittest discover tests
node --test tests/*.test.mjs
```

Não é preciso instalar pacotes: o segundo comando usa Node 22 ou superior e o Google Chrome. A conferência com o CSV original só roda onde ele existe em `data/raw/`; no GitHub Actions, o `build_data.py` é testado com uma amostra pequena.

**Tecnologias:** Python (biblioteca padrão), HTML, CSS, JavaScript e Chart.js.
