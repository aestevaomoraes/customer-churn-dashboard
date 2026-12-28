"""Testes dos dados publicados e do build_data.py. Rode com: python -m unittest discover tests"""

import contextlib
import csv
import io
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest import mock

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))
import build_data  # noqa: E402

PUBLISHED = ROOT / "docs" / "data" / "churn.json"


def build(source: Path, folder: Path) -> bytes:
    """Roda o build_data em uma pasta temporária, sem tocar nos arquivos do projeto."""
    output = folder / "churn.json"
    with (
        mock.patch.multiple(build_data, ROOT=folder, SOURCE=source, OUTPUTS=[output]),
        contextlib.redirect_stdout(io.StringIO()),
    ):
        build_data.main()
    return output.read_bytes()


class PublishedData(unittest.TestCase):
    def setUp(self):
        self.data = json.loads(PUBLISHED.read_text(encoding="utf-8"))

    def test_copies_are_identical(self):
        self.assertEqual(PUBLISHED.read_bytes(), (ROOT / "data/processed/churn.json").read_bytes())

    def test_file_stays_light(self):
        self.assertLess(PUBLISHED.stat().st_size, 100 * 1024)

    def test_every_breakdown_adds_up_to_the_total(self):
        data = self.data
        breakdowns = {name: list(cells.values()) for name, cells in data["categories"].items()}
        breakdowns["tenure"] = [row[1:] for row in data["tenure_months"]]
        breakdowns["charges"] = [row[1:] for row in data["monthly_charges"]["bins"]]
        breakdowns["cube"] = [row[-4:] for row in data["cube"]["rows"]]
        for name, cells in breakdowns.items():
            with self.subTest(name):
                self.assertEqual([round(sum(c), 2) for c in zip(*cells)], data["total"])

    def test_raw_data_is_not_versioned(self):
        tracked = subprocess.run(
            ["git", "ls-files", "data/raw", "*.csv", "*.zip"],
            cwd=ROOT, capture_output=True, text=True, check=True,
        )
        self.assertEqual(tracked.stdout, "")


class BuildData(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.folder = Path(temp.name)

    def build_sample(self, *changes: dict) -> dict:
        base = {col: "No" for col in build_data.CATEGORIES}
        base |= {"id": "0", "SeniorCitizen": "0", "tenure": "1", "MonthlyCharges": "20.10", "Churn": "No"}
        source = self.folder / "train.csv"
        with source.open("w", encoding="utf-8", newline="") as f:
            writer = csv.DictWriter(f, base)
            writer.writeheader()
            writer.writerows(base | change for change in changes)
        return json.loads(build(source, self.folder))

    def test_aggregates_a_small_sample(self):
        data = self.build_sample(
            {},
            {"Churn": "Yes", "MonthlyCharges": "70.20", "SeniorCitizen": "1"},
            {"Churn": "Yes", "MonthlyCharges": "29.99", "tenure": "72"},
        )
        self.assertEqual(data["total"], [3, 2, 120.29, 100.19])
        self.assertEqual(data["categories"]["SeniorCitizen"]["Yes"], [1, 1, 70.2, 70.2])
        self.assertEqual(data["monthly_charges"]["bins"], [[20, 2, 1, 50.09, 29.99], [70, 1, 1, 70.2, 70.2]])
        self.assertEqual(len(data["cube"]["rows"]), 3)

    def test_tenure_band_limits(self):
        expected = {0: "0-6", 6: "0-6", 7: "7-12", 12: "7-12", 13: "13-24", 24: "13-24",
                    25: "25-48", 48: "25-48", 49: "49-72", 72: "49-72"}
        self.assertEqual({t: build_data.tenure_band(t) for t in expected}, expected)
        with self.assertRaises(ValueError):
            build_data.tenure_band(73)

    def test_rejects_unexpected_churn(self):
        with self.assertRaises(ValueError):
            self.build_sample({"Churn": "Maybe"})

    @unittest.skipUnless(build_data.SOURCE.exists(), "train.csv não está em data/raw/")
    def test_published_data_matches_raw_csv(self):
        self.assertEqual(build(build_data.SOURCE, self.folder), PUBLISHED.read_bytes())

        # Conferência independente do build_data, com um filtro combinado.
        dims = json.loads(PUBLISHED.read_text(encoding="utf-8"))["cube"]
        filters = {"Contract": "Month-to-month", "InternetService": "Fiber optic", "SeniorCitizen": "Yes"}
        wanted = {dims["dims"].index(d): dims["values"][d].index(v) for d, v in filters.items()}
        cube = [row[-4:] for row in dims["rows"] if all(row[i] == v for i, v in wanted.items())]
        with build_data.SOURCE.open(encoding="utf-8", newline="") as f:
            rows = [
                (float(r["MonthlyCharges"]), r["Churn"] == "Yes") for r in csv.DictReader(f)
                if (r["Contract"], r["InternetService"], r["SeniorCitizen"]) == ("Month-to-month", "Fiber optic", "1")
            ]
        lost = [charge for charge, churned in rows if churned]
        self.assertEqual(
            [round(sum(c), 2) for c in zip(*cube)],
            [len(rows), len(lost), round(sum(c for c, _ in rows), 2), round(sum(lost), 2)],
        )


if __name__ == "__main__":
    unittest.main()
