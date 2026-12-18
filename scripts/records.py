
import csv
from pathlib import Path
from collections import Counter
from itertools import combinations

YEARS = [2008, 2022, 2025]
CATEGORIES = ["receiving", "rushing", "scrimmage"]


def load_records(year, category):
    path = Path(
        f"data/{year}/{category}/{year}_{category}.csv"
    )

    with path.open(encoding="utf-8-sig", newline="") as f:
        return Counter(
            (
                row["name_display"].strip(),
                row["team_name_abbr"].strip(),
                row["age"].strip()
            )
            for row in csv.DictReader(f)
        )


for year in YEARS:
    print(f"\n========== {year} ==========")

    datasets = {
        category: load_records(year, category)
        for category in CATEGORIES
    }

    for category, records in datasets.items():
        print(f"\nDuplicates in {category}:")

        for key, count in records.items():
            if count > 1:
                print(f"  {key}: {count} records")

    for a, b in combinations(CATEGORIES, 2):
        print(f"\n--- {a} vs {b} ---")

        for key, count in (datasets[a] - datasets[b]).items():
            print(f"  Excess in {a}: {key} x{count}")

        for key, count in (datasets[b] - datasets[a]).items():
            print(f"  Excess in {b}: {key} x{count}")

