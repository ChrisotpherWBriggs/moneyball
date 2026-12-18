
import csv
from pathlib import Path
from collections import Counter
from decimal import Decimal

ROOT = Path(__file__).resolve().parent
DATA = ROOT / "data"

TD_FIELDS = [
    "rushtd",
    "rectd",
    "prtd",
    "krtd",
    "frtd",
    "ditd",
    "otd"
]

YEARS = range(1970, 2026)
CATEGORIES = ["team", "opponent"]

summary = Counter()
blanks = Counter()
mismatches = []

for year in YEARS:

    for category in CATEGORIES:

        path = (
            DATA / str(year) / category
            / f"{year}_team_scoring.csv"
        )

        with path.open(
            encoding="utf-8-sig", newline=""
        ) as f:

            for row in csv.DictReader(f):

                rank = row["ranker"].strip()

                if not rank.isdigit():
                    continue

                summary["records"] += 1

                missing = [
                    field for field in TD_FIELDS
                    if not row[field].strip()
                ]

                if missing:

                    summary["records_with_blanks"] += 1

                    for field in missing:
                        blanks[(category, field)] += 1

                if not row["alltd"].strip():

                    summary["missing_total_td"] += 1
                    continue

                calculated = sum(
                    Decimal(row[field].strip() or "0")
                    for field in TD_FIELDS
                )

                reported = Decimal(row["alltd"])

                if calculated == reported:

                    summary["balanced"] += 1

                    if missing:
                        summary["balanced_with_blanks"] += 1

                else:

                    summary["imbalanced"] += 1

                    if missing:
                        summary["imbalanced_with_blanks"] += 1

                    mismatches.append((
                        year,
                        category,
                        row["team"],
                        calculated,
                        reported,
                        calculated - reported
                    ))


print("========== BLANK FIELD COUNTS ==========")

for (category, field), count in sorted(blanks.items()):

    print(f"{category:<12} {field:<15} {count:>8,}")


print("\n========== TOUCHDOWN MISMATCHES ==========")

for item in mismatches:

    year, category, team, calc, reported, diff = item

    print(
        f"{year} | {category:<10} | "
        f"{team:<28} | "
        f"Calculated: {calc:>3} | "
        f"Reported: {reported:>3} | "
        f"Difference: {diff}"
    )


print("\n========== SUMMARY ==========")

for metric, count in sorted(summary.items()):

    print(f"{metric:<30} {count:>8,}")


print("\n========== 2025 JETS INTERCEPTIONS ==========")

for table in ["passing", "team_stats"]:

    path = (
        DATA / "2025" / "opponent"
        / f"2025_{table}.csv"
    )

    with path.open(
        encoding="utf-8-sig", newline=""
    ) as f:

        for row in csv.DictReader(f):

            if row["team"].strip() == "New York Jets":

                print(
                    f"{table:<15} "
                    f"pass_int = {row['pass_int']!r}"
                )

