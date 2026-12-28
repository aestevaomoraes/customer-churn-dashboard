"""Quick streaming inspection of raw Kaggle Playground S6E3 CSV datasets."""

from collections import Counter
import csv
from pathlib import Path
import sys

NULL_TOKENS = {"", "na", "n/a", "nan", "null", "none"}
POSITIVE_CHURN_TOKENS = {"yes", "1", "true"}
MAX_CARDINALITY = 50


def is_int_string(value: str) -> bool:
    if value.isdigit():
        return True
    return len(value) > 1 and value[0] in "+-" and value[1:].isdigit()


def inspect_csv(path: Path, target_col: str | None = None) -> dict:
    with path.open("r", encoding="utf-8", newline="") as f:
        reader = csv.reader(f)
        headers = next(reader)
        n_cols = len(headers)

        target_idx = (
            headers.index(target_col)
            if target_col is not None and target_col in headers
            else None
        )

        null_counts = [0] * n_cols
        non_null_counts = [0] * n_cols
        can_be_int = [True] * n_cols
        can_be_float = [True] * n_cols
        counters: list[Counter[str] | None] = [Counter() for _ in range(n_cols)]
        churn_yes_counts: list[Counter[str] | None] = (
            [Counter() for _ in range(n_cols)] if target_idx is not None else []
        )
        num_min: list[float | None] = [None] * n_cols
        num_max: list[float | None] = [None] * n_cols
        num_sum = [0.0] * n_cols

        row_count = 0
        for row in reader:
            row_count += 1
            is_churn_yes = False
            if target_idx is not None and target_idx < len(row):
                is_churn_yes = row[target_idx].strip().lower() in POSITIVE_CHURN_TOKENS

            for i in range(n_cols):
                raw_val = row[i] if i < len(row) else ""
                val = raw_val.strip()
                if val.lower() in NULL_TOKENS:
                    null_counts[i] += 1
                    continue

                non_null_counts[i] += 1

                if can_be_int[i]:
                    if is_int_string(val):
                        num = float(val)
                    else:
                        can_be_int[i] = False
                        try:
                            num = float(val)
                        except ValueError:
                            can_be_float[i] = False
                            num = None
                elif can_be_float[i]:
                    try:
                        num = float(val)
                    except ValueError:
                        can_be_float[i] = False
                        num = None
                else:
                    num = None

                if num is not None:
                    if num_min[i] is None or num < num_min[i]:
                        num_min[i] = num
                    if num_max[i] is None or num > num_max[i]:
                        num_max[i] = num
                    num_sum[i] += num

                counter = counters[i]
                if counter is not None:
                    counter[val] += 1
                    if target_idx is not None and is_churn_yes:
                        churn_yes_counts[i][val] += 1
                    if len(counter) > MAX_CARDINALITY:
                        counters[i] = None
                        if target_idx is not None:
                            churn_yes_counts[i] = None

    inferred_types: list[str] = []
    for i in range(n_cols):
        if non_null_counts[i] == 0:
            inferred_types.append("empty")
        elif can_be_int[i]:
            inferred_types.append("int")
        elif can_be_float[i]:
            inferred_types.append("float")
        else:
            inferred_types.append("str")

    total_nulls = sum(null_counts)
    print(f"\n=== {path.name} ===")
    print(f"Linhas: {row_count:,} | Colunas: {n_cols} | Nulos totais: {total_nulls:,}")
    print(f"{'Coluna':<20} {'Tipo':<8} {'Nulos':>10} {'% Nulos':>9} {'Únicos':>8}")
    print("-" * 59)
    for i, col in enumerate(headers):
        pct_null = (null_counts[i] / row_count * 100) if row_count else 0.0
        uniques = str(len(counters[i])) if counters[i] is not None else f">{MAX_CARDINALITY}"
        print(
            f"{col:<20} {inferred_types[i]:<8} {null_counts[i]:>10,} {pct_null:>8.2f}% {uniques:>8}"
        )

    return {
        "headers": headers,
        "row_count": row_count,
        "inferred_types": inferred_types,
        "null_counts": null_counts,
        "non_null_counts": non_null_counts,
        "counters": counters,
        "churn_yes_counts": churn_yes_counts,
        "num_min": num_min,
        "num_max": num_max,
        "num_sum": num_sum,
    }


def main() -> None:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")

    raw_dir = Path(__file__).resolve().parent.parent / "data" / "raw"
    train_summary = inspect_csv(raw_dir / "train.csv", target_col="Churn")
    inspect_csv(raw_dir / "test.csv")

    headers = train_summary["headers"]
    row_count = train_summary["row_count"]
    inferred_types = train_summary["inferred_types"]
    counters = train_summary["counters"]
    churn_yes_counts = train_summary["churn_yes_counts"]
    non_null_counts = train_summary["non_null_counts"]
    num_min = train_summary["num_min"]
    num_max = train_summary["num_max"]
    num_sum = train_summary["num_sum"]

    if "Churn" in headers:
        target_idx = headers.index("Churn")
        target_counter = counters[target_idx]
        print("\n=== Distribuição da variável alvo (Churn) em train.csv ===")
        if target_counter is not None:
            for val, count in target_counter.most_common():
                pct = (count / row_count * 100) if row_count else 0.0
                print(f"  {val:<10} {count:>10,} ({pct:>6.2f}%)")

    print("\n=== Principais categorias em train.csv ===")
    for i, col in enumerate(headers):
        if col == "Churn":
            continue
        if inferred_types[i] != "str" and col != "SeniorCitizen":
            continue
        counter = counters[i]
        if counter is None:
            continue
        print(f"\n[{col}]")
        churn_counter = churn_yes_counts[i] if churn_yes_counts else None
        for val, count in counter.most_common(10):
            pct = (count / row_count * 100) if row_count else 0.0
            churn_yes = churn_counter.get(val, 0) if churn_counter is not None else 0
            churn_rate = (churn_yes / count * 100) if count else 0.0
            print(f"  {val:<28} {count:>10,} ({pct:>6.2f}%) | Churn: {churn_rate:>6.2f}%")

    print("\n=== Resumo numérico (train.csv) ===")
    print(f"{'Coluna':<18} {'Min':>12} {'Média':>12} {'Max':>12}")
    print("-" * 57)
    for i, col in enumerate(headers):
        if inferred_types[i] not in {"int", "float"}:
            continue
        if col in {"id", "SeniorCitizen"}:
            continue
        n = non_null_counts[i]
        mean = (num_sum[i] / n) if n else 0.0
        print(f"{col:<18} {num_min[i]:>12.2f} {mean:>12.2f} {num_max[i]:>12.2f}")


if __name__ == "__main__":
    main()
