# Customer Churn Dashboard (Kaggle Playground S6E3)

## Objetivo
Construir e publicar um dashboard interativo de análise de **Customer Churn** baseado no dataset do **Kaggle Playground Series S6E3**, hospedado via **GitHub Pages**.

## Estrutura de Pastas
- `data/raw/` — Dados brutos baixados do Kaggle (CSVs e ZIPs; nunca versionados).
- `data/processed/` — Dados tratados, agregados e prontos para consumo pelo dashboard.
- `scripts/` — Scripts de pré-processamento, análise exploratória e geração de artefatos.
- `docs/` — Arquivos estáticos do dashboard publicados no GitHub Pages.

## Deploy
- Exclusivamente via **GitHub Pages**, publicando a pasta `docs/` diretamente a partir da branch principal (*Deploy from a branch* → `/docs`).

## Regras do Projeto
- **Nunca commitar CSVs brutos** (nem arquivos `.zip` originais) em `data/raw/`.
- Manter `.gitignore` atualizado para bloquear `data/raw/*.csv`, `data/raw/*.zip`, `.env`, `__pycache__/` e `.DS_Store`.
- Manter os dados publicados em `docs/` leves e pré-agregados para carregamento rápido no GitHub Pages.
