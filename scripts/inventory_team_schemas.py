
import csv
from pathlib import Path
from collections import defaultdict, Counter

ROOT = Path(__file__).resolve().parent
DATA = ROOT / "data"
REPORT = ROOT / "team_schema_inventory.csv"

YEARS = range(1970, 2026)
CATEGORIES = ["team", "opponent"]

schemas = defaultdict(lambda: defaultdict(list))
table_years = defaultdict(set)
column_years = defaultdict(set)
file_counts = Counter()
row_counts = Counter()
issues = []


def year_ranges(years):

    years = sorted(set(years))

    if not years:
        return ""

    ranges = []
    start = previous = years[0]

    for year in years[1:]:

        if year == previous + 1:
            previous = year
            continue

        ranges.append(
            str(start) if start == previous
            else f"{start}-{previous}"
        )

        start = previous = year

    ranges.append(
        str(start) if start == previous
        else f"{start}-{previous}"
    )

    return ", ".join(ranges)


for year in YEARS:

    for category in CATEGORIES:

        directory = DATA / str(year) / category

        if not directory.is_dir():

            issues.append(
                (year, category, "MISSING_DIRECTORY")
            )

            continue

        files = sorted(directory.glob("*.csv"))

        if not files:

            issues.append(
                (year, category, "EMPTY_DIRECTORY")
            )

        for path in files:

            prefix = f"{year}_"

            if not path.stem.startswith(prefix):

                issues.append(
                    (year, category,
                     f"UNEXPECTED_FILENAME: {path.name}")
                )

                continue

            table = path.stem[len(prefix):]
            key = (category, table)

            with path.open(
                encoding="utf-8-sig", newline=""
            ) as f:

                reader = csv.reader(f)
                header = next(reader, None)

                if not header:

                    issues.append(
                        (year, category,
                         f"EMPTY_FILE: {path.name}")
                    )

                    continue

                header = tuple(
                    field.strip() for field in header
                )

                if len(header) != len(set(header)):

                    issues.append(
                        (year, category,
                         f"DUPLICATE_COLUMNS: {path.name}")
                    )

                rows = 0

                for row in reader:

                    if not row:
                        continue

                    rows += 1

                    if len(row) != len(header):

                        issues.append(
                            (year, category,
                             f"MALFORMED_ROW: {path.name}"
                             f" line {reader.line_num}")
                        )

                if rows == 0:

                    issues.append(
                        (year, category,
                         f"NO_DATA_ROWS: {path.name}")
                    )

            schemas[key][header].append(year)
            table_years[key].add(year)

            file_counts[category] += 1
            row_counts[category] += rows

            for column in header:

                column_years[
                    (category, table, column)
                ].add(year)


print("\n========== TABLE INVENTORY ==========")

print(
    f"{'CATEGORY':<12} "
    f"{'TABLE':<30} "
    f"{'YEARS':>6} "
    f"{'SCHEMAS':>8}  "
    f"COVERAGE"
)

for key in sorted(schemas):

    category, table = key
    years = table_years[key]

    print(
        f"{category:<12} "
        f"{table:<30} "
        f"{len(years):>6} "
        f"{len(schemas[key]):>8}  "
        f"{year_ranges(years)}"
    )


print("\n========== SCHEMA DEFINITIONS ==========")

report_rows = []

for key in sorted(schemas):

    category, table = key

    print(f"\n--- {category}/{table} ---")

    variants = sorted(
        schemas[key].items(),
        key=lambda item: min(item[1])
    )

    for variant, (header, years) in enumerate(
        variants, start=1
    ):

        coverage = year_ranges(years)

        print(
            f"Schema {variant}: "
            f"{len(header)} columns | {coverage}"
        )

        print(",".join(header))

        report_rows.append({
            "category": category,
            "table": table,
            "schema_variant": variant,
            "column_count": len(header),
            "season_count": len(years),
            "first_season": min(years),
            "last_season": max(years),
            "coverage": coverage,
            "columns": ",".join(header)
        })


print("\n========== COLUMN COVERAGE CHANGES ==========")

for key in sorted(column_years):

    category, table, column = key
    years = column_years[key]

    if years == table_years[(category, table)]:
        continue

    print(
        f"{category}/{table}/{column}: "
        f"{year_ranges(years)}"
    )


print("\n========== MATCHING TABLES ==========")

team_tables = {
    table for category, table in schemas
    if category == "team"
}

opponent_tables = {
    table for category, table in schemas
    if category == "opponent"
}

for table in sorted(team_tables & opponent_tables):

    team_columns = set().union(
        *schemas[("team", table)].keys()
    )

    opponent_columns = set().union(
        *schemas[("opponent", table)].keys()
    )

    shared = team_columns & opponent_columns

    print(f"\n--- {table} ---")

    print(
        "Shared columns: "
        + ", ".join(sorted(shared))
    )

    print(
        "Team only: "
        + ", ".join(
            sorted(team_columns - opponent_columns)
        )
    )

    print(
        "Opponent only: "
        + ", ".join(
            sorted(opponent_columns - team_columns)
        )
    )


print("\n========== STRUCTURAL FINDINGS ==========")

for year, category, issue in issues:

    print(f"{year} | {category} | {issue}")

if not issues:
    print("No structural findings.")


fields = [
    "category",
    "table",
    "schema_variant",
    "column_count",
    "season_count",
    "first_season",
    "last_season",
    "coverage",
    "columns"
]

with REPORT.open(
    "w", encoding="utf-8", newline=""
) as f:

    writer = csv.DictWriter(f, fieldnames=fields)
    writer.writeheader()
    writer.writerows(report_rows)


print("\n========== INVENTORY SUMMARY ==========")

for category in CATEGORIES:

    print(
        f"{category:<12} "
        f"{file_counts[category]:>6,} files | "
        f"{row_counts[category]:>10,} rows"
    )

print(f"\nTotal files:           {sum(file_counts.values()):,}")
print(f"Total rows:            {sum(row_counts.values()):,}")
print(f"Distinct table types:  {len(schemas):,}")
print(f"Schema configurations: {len(report_rows):,}")
print(f"Structural findings:   {len(issues):,}")
print(f"Detailed report:       {REPORT}")

