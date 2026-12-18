
import csv
from pathlib import Path
from collections import Counter, defaultdict
from itertools import combinations
from decimal import Decimal, InvalidOperation

YEARS = range(1970, 2026)
CATEGORIES = ["receiving", "rushing", "scrimmage"]

ROOT = Path(__file__).resolve().parent
DATA = ROOT / "data"
REPORT = ROOT / "audit_scrimmage.csv"

IDENTITY = ("name_display", "team_name_abbr", "age")

# These fields are table-specific or require separate
# identity resolution, so exclude them from value comparison.
EXCLUDED = {
    "ranker",
    "player_id",
    "awards"
}

issues = []
summary = Counter()
missing_ids = Counter()
record_counts = Counter()


def report(year, category, issue, key="", field="",
           expected="", actual=""):

    issues.append({
        "season": year,
        "category": category,
        "issue": issue,
        "record": str(key),
        "field": field,
        "expected": expected,
        "actual": actual
    })

    summary[issue] += 1


def normalize(value):
    """Compare numeric values without formatting differences."""
    value = value.strip()

    if not value:
        return None

    try:
        number = Decimal(value)

        if number.is_finite():
            return number

    except InvalidOperation:
        pass

    return value


def load_records(year, category):

    path = DATA / str(year) / category / (
        f"{year}_{category}.csv"
    )

    records = defaultdict(list)

    if not path.is_file():
        report(year, category, "MISSING_FILE")
        return None

    with path.open(encoding="utf-8-sig", newline="") as f:

        reader = csv.DictReader(f)

        for row in reader:

            if None in row or any(v is None for v in row.values()):
                report(year, category, "MALFORMED_ROW",
                       reader.line_num)
                continue
                # Exclude PFR aggregate rows from player-level validation.
    
            if row["name_display"].strip() == "League Average":
                continue

            key = tuple(row[field].strip() for field in IDENTITY)

            records[key].append(row)
            record_counts[category] += 1

            if not all(key):
                report(year, category, "INCOMPLETE_IDENTITY", key)

            if row["season"].strip() != str(year):
                report(
                    year, category, "INCORRECT_SEASON",
                    key, "season", year, row["season"]
                )

            if not row["player_id"].strip():
                missing_ids[category] += 1

    for key, rows in records.items():

        if len(rows) > 1:
            report(
                year, category, "DUPLICATE_KEY",
                key, expected=1, actual=len(rows)
            )

    return records


def compare_datasets(year, a, b, left, right):

    label = f"{a} vs {b}"

    for key in sorted(left.keys() - right.keys()):
        report(year, b, "MISSING_RECORD", key,
               expected=f"Present in {a}")

    for key in sorted(right.keys() - left.keys()):
        report(year, a, "MISSING_RECORD", key,
               expected=f"Present in {b}")

    for key in sorted(left.keys() & right.keys()):

        # Do not arbitrarily select a duplicate record.
        if len(left[key]) != 1 or len(right[key]) != 1:
            continue

        row_a = left[key][0]
        row_b = right[key][0]

        fields = (
            row_a.keys() & row_b.keys()
        ) - EXCLUDED - set(IDENTITY)

        for field in sorted(fields):

            value_a = normalize(row_a[field])
            value_b = normalize(row_b[field])

            if value_a != value_b:
                report(
                    year, label, "VALUE_MISMATCH",
                    key, field,
                    row_a[field], row_b[field]
                )

        id_a = row_a["player_id"].strip()
        id_b = row_b["player_id"].strip()

        if id_a and id_b and id_a != id_b:
            report(
                year, label, "PLAYER_ID_CONFLICT",
                key, "player_id", id_a, id_b
            )


def validate_scrimmage(year, records):

    for key, rows in records.items():

        if len(rows) != 1:
            continue

        row = rows[0]

        def number(field):
            value = normalize(row.get(field, ""))
            return value if isinstance(value, Decimal) else None

        equations = [
            ("touches", "rush_att", "rec"),
            ("yds_from_scrimmage", "rush_yds", "rec_yds"),
            ("rush_receive_td", "rush_td", "rec_td")
        ]

        for result, left, right in equations:

            a = number(left)
            b = number(right)
            actual = number(result)

            if None in (a, b, actual):
                report(
                    year, "scrimmage", "UNVERIFIABLE_TOTAL",
                    key, result
                )
                continue

            expected = a + b

            if actual != expected:
                report(
                    year, "scrimmage", "INVALID_TOTAL",
                    key, result, expected, actual
                )

        touches = number("touches")
        yards = number("yds_from_scrimmage")
        actual = number("yds_per_touch")

        if touches is not None and touches < 0:
            report(
                year, "scrimmage", "NEGATIVE_TOUCHES",
                key, "touches", ">= 0", touches
            )

        if touches is not None and touches > 0:

            if yards is None or actual is None:
                report(
                    year, "scrimmage", "UNVERIFIABLE_RATE",
                    key, "yds_per_touch"
                )
                continue

            expected = yards / touches

            # Allow for PFR's one-decimal-place rounding.
            if abs(expected - actual) > Decimal("0.050001"):
                report(
                    year, "scrimmage", "INVALID_RATE",
                    key, "yds_per_touch",
                    round(expected, 4), actual
                )


for year in YEARS:

    before = len(issues)

    datasets = {
        category: load_records(year, category)
        for category in CATEGORIES
    }

    for a, b in combinations(CATEGORIES, 2):

        if datasets[a] is None or datasets[b] is None:
            continue

        compare_datasets(
            year, a, b, datasets[a], datasets[b]
        )

    if datasets["scrimmage"] is not None:
        validate_scrimmage(year, datasets["scrimmage"])

    count = len(issues) - before
    status = "PASS" if count == 0 else f"{count} findings"

    print(f"{year}: {status}")


fields = [
    "season",
    "category",
    "issue",
    "record",
    "field",
    "expected",
    "actual"
]

with REPORT.open("w", encoding="utf-8", newline="") as f:

    writer = csv.DictWriter(f, fieldnames=fields)
    writer.writeheader()
    writer.writerows(issues)


print("\n========== AUDIT SUMMARY ==========")

for issue, count in sorted(summary.items()):
    print(f"{issue:<30} {count:>8,}")

print("\n========== RECORD COUNTS ==========")

for category in CATEGORIES:
    print(f"{category:<20} {record_counts[category]:>10,}")

print("\n========== MISSING PLAYER IDs ==========")

for category in CATEGORIES:

    total = record_counts[category]
    missing = missing_ids[category]
    pct = missing / total * 100 if total else 0

    print(
        f"{category:<20} "
        f"{missing:>8,} / {total:>8,} "
        f"({pct:.2f}%)"
    )

print(f"\nTotal records examined: {sum(record_counts.values()):,}")
print(f"Total audit findings:   {len(issues):,}")
print(f"Detailed report:        {REPORT}")

