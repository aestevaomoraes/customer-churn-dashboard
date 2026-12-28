"""Gera os dados agregados do dashboard a partir de data/raw/train.csv.

Saída: data/processed/churn.json e uma cópia idêntica em docs/data/churn.json
(o GitHub Pages só publica docs/). Usa apenas a biblioteca padrão.

Em todas as agregações: n = clientes, churn = clientes que cancelaram,
mrr = soma de MonthlyCharges, mrr_churn = a mesma soma só entre quem cancelou.
"""

from collections import defaultdict
import csv
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parent.parent
SOURCE = ROOT / "data" / "raw" / "train.csv"
OUTPUTS = [
    ROOT / "data" / "processed" / "churn.json",
    ROOT / "docs" / "data" / "churn.json",
]

CATEGORIES = [
    "gender", "SeniorCitizen", "Partner", "Dependents", "PhoneService",
    "MultipleLines", "InternetService", "OnlineSecurity", "OnlineBackup",
    "DeviceProtection", "TechSupport", "StreamingTV", "StreamingMovies",
    "Contract", "PaperlessBilling", "PaymentMethod",
]
# Dimensões que podem ser filtradas em conjunto no dashboard.
CUBE_DIMS = [
    "TenureBand", "Contract", "InternetService", "PaymentMethod",
    "SeniorCitizen", "Partner", "Dependents",
]
TENURE_BANDS = [(6, "0-6"), (12, "7-12"), (24, "13-24"), (48, "25-48"), (72, "49-72")]
CHARGE_STEP = 10  # largura das faixas de MonthlyCharges
METRICS = ["n", "churn", "mrr", "mrr_churn"]


def tenure_band(tenure: int) -> str:
    for upper, label in TENURE_BANDS:
        if 0 <= tenure <= upper:
            return label
    raise ValueError(f"tenure fora do intervalo esperado: {tenure}")


def new_cell() -> list[int]:
    return [0, 0, 0, 0]  # valores monetários em centavos, para somar sem erro


def as_metrics(cell: list[int]) -> list:
    n, churn, cents, cents_churn = cell
    return [n, churn, round(cents / 100, 2), round(cents_churn / 100, 2)]


def main() -> None:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")

    total = new_cell()
    categories = {col: defaultdict(new_cell) for col in CATEGORIES}
    by_tenure = defaultdict(new_cell)
    by_charge = defaultdict(new_cell)
    cube = defaultdict(new_cell)

    with SOURCE.open(encoding="utf-8", newline="") as f:
        for row in csv.DictReader(f):
            if row["Churn"] not in ("Yes", "No"):
                raise ValueError(f"Churn inesperado no id {row['id']}: {row['Churn']!r}")
            churned = row["Churn"] == "Yes"
            cents = round(float(row["MonthlyCharges"]) * 100)
            tenure = int(row["tenure"])
            row["SeniorCitizen"] = {"0": "No", "1": "Yes"}[row["SeniorCitizen"]]
            row["TenureBand"] = tenure_band(tenure)

            cells = [categories[col][row[col]] for col in CATEGORIES]
            cells += [
                total,
                by_tenure[tenure],
                by_charge[cents // (CHARGE_STEP * 100) * CHARGE_STEP],
                cube[tuple(row[d] for d in CUBE_DIMS)],
            ]
            for cell in cells:
                cell[0] += 1
                cell[2] += cents
                if churned:
                    cell[1] += 1
                    cell[3] += cents

    # O cubo guarda índices em vez de textos para reduzir o tamanho do arquivo.
    values = {
        dim: (
            [label for _, label in TENURE_BANDS]
            if dim == "TenureBand"
            else sorted(categories[dim])
        )
        for dim in CUBE_DIMS
    }
    index = {dim: {v: i for i, v in enumerate(vals)} for dim, vals in values.items()}

    data = {
        "source": "Kaggle Playground Series S6E3 (train.csv)",
        "metrics": METRICS,
        "total": as_metrics(total),
        "categories": {
            col: {v: as_metrics(c) for v, c in sorted(cells.items())}
            for col, cells in categories.items()
        },
        "tenure_months": [[t, *as_metrics(c)] for t, c in sorted(by_tenure.items())],
        "monthly_charges": {
            "step": CHARGE_STEP,
            "bins": [[b, *as_metrics(c)] for b, c in sorted(by_charge.items())],
        },
        "cube": {
            "dims": CUBE_DIMS,
            "values": values,
            "rows": sorted(
                [index[d][v] for d, v in zip(CUBE_DIMS, key)] + as_metrics(c)
                for key, c in cube.items()
            ),
        },
    }

    text = json.dumps(data, ensure_ascii=False, separators=(",", ":"))
    for path in OUTPUTS:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8", newline="\n")
        print(f"{path.relative_to(ROOT).as_posix()}: {path.stat().st_size / 1024:.1f} KB")
    print(f"{total[0]:,} clientes | {len(cube):,} combinações no cubo")


if __name__ == "__main__":
    main()
