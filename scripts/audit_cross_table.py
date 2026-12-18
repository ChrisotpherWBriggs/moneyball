
import csv
from pathlib import Path
from collections import Counter
from decimal import Decimal, InvalidOperation

ROOT = Path(__file__).resolve().parent.parent
DATA = ROOT / "data"
REPORTS = ROOT / "reports"

REPORTS.mkdir(parents=True, exist_ok=True)

YEARS = range(1970, 2026)
CATEGORIES = ("team", "opponent")

RULES = [
    ("team_stats", "pass_cmp", "passing", "pass_cmp"),
    ("team_stats", "pass_att", "passing", "pass_att"),
    ("team_stats", "pass_td", "passing", "pass_td"),
    ("team_stats", "pass_int", "passing", "pass_int"),

    ("team_stats", "rush_att", "rushing", "rush_att"),
    ("team_stats", "rush_yds", "rushing", "rush_yds"),
    ("team_stats", "rush_td", "rushing", "rush_td"),

    ("team_stats", "points", "team_scoring", "scoring"),
    ("passing", "pass_td", "team_scoring", "rectd"),
    ("rushing", "rush_td", "team_scoring", "rushtd"),

    ("kicking", "xpm", "team_scoring", "xpm"),
    ("kicking", "xpa", "team_scoring", "xpa"),
    ("kicking", "fgm", "team_scoring", "fgm"),
    ("kicking", "fga", "team_scoring", "fga"),

    ("returns", "punt_ret_td", "team_scoring", "prtd"),
    ("returns", "kick_ret_td", "team_scoring", "krtd"),
]

TABLES = sorted({
    table
    for rule in RULES
    for table in (rule[0], rule[2])
})

summary = Counter()
rule_summary = Counter()
findings = []
recoveries = []
structural_issues = []


def number(raw):
    if raw is None:
        return None

    try:
        value = Decimal(raw.strip())
        return value if value.is_finite() else None
    except (InvalidOperation, AttributeError):
        return None


def expected_teams(year):
    if year <= 1975:
        return 26
    if year <= 1994:
        return 28
    if year <= 1998:
        return 30
    if year <= 2001:
        return 31
    return 32


def structural(year, category, table, issue, detail):
    structural_issues.append({
        "season": year,
        "category": category,
        "table": table,
        "issue": issue,
        "detail": detail,
    })
    summary["structural_issues"] += 1


def load_table(year, category, table):
    path = DATA / str(year) / category / f"{year}_{table}.csv"

    if not path.is_file():
        structural(year, category, table,
                   "MISSING_FILE", str(path))
        return None

    records = {}
    valid = True

    with path.open(encoding="utf-8-sig", newline="") as f:
        reader = csv.DictReader(f)
        required = {"season", "team", "ranker", "g"}

        if not required.issubset(reader.fieldnames or []):
            structural(year, category, table,
                       "MISSING_COLUMNS", str(reader.fieldnames))
            return None

        for row in reader:
            if None in row or any(v is None for v in row.values()):
                structural(year, category, table,
                           "MALFORMED_ROW", str(reader.line_num))
                valid = False
                continue

            rank = number(row["ranker"])

            if (
                rank is None
                or rank <= 0
                or rank != rank.to_integral_value()
            ):
                summary["excluded_rows"] += 1
                continue

            name = row["team"].strip()
            games = number(row["g"])

            if not name or name in records:
                structural(year, category, table,
                           "INVALID_TEAM_IDENTITY", name)
                valid = False
                continue

            if row["season"].strip() != str(year):
                structural(year, category, table,
                           "INCORRECT_SEASON", name)
                valid = False

            if (
                games is None
                or games <= 0
                or games != games.to_integral_value()
            ):
                structural(year, category, table,
                           "INVALID_GAMES", name)
                valid = False

            records[name] = row

    if len(records) != expected_teams(year):
        structural(
            year, category, table,
            "TEAM_COUNT_MISMATCH",
            f"Expected {expected_teams(year)}, found {len(records)}"
        )
        valid = False

    summary["files_loaded"] += 1
    summary["team_rows_loaded"] += len(records)

    return records if valid else None


def classify(row, field):
    if field not in row:
        return "ABSENT_COLUMN", None

    raw = row[field]

    if raw is None or not raw.strip():
        return "BLANK", None

    value = number(raw)

    if (
        value is None
        or value < 0
        or value != value.to_integral_value()
    ):
        return "INVALID", None

    return "PRESENT", value


def compare(year, category, rule, tables):
    ta, fa, tb, fb = rule
    rule_id = f"{ta}.{fa} = {tb}.{fb}"

    left = tables[ta]
    right = tables[tb]

    if left is None or right is None:
        summary["rules_skipped"] += 1
        return

    if left.keys() != right.keys():
        structural(
            year, category, f"{ta}/{tb}",
            "TEAM_SET_MISMATCH",
            f"Left only: {sorted(left.keys() - right.keys())}; "
            f"Right only: {sorted(right.keys() - left.keys())}"
        )
        summary["rules_skipped"] += 1
        return

    for team in sorted(left):
        a = left[team]
        b = right[team]

        if number(a["g"]) != number(b["g"]):
            structural(year, category, f"{ta}/{tb}",
                       "GAMES_MISMATCH", team)
            summary["comparisons_skipped"] += 1
            continue

        sa, va = classify(a, fa)
        sb, vb = classify(b, fb)

        summary["comparisons_attempted"] += 1

        record = {
            "season": year,
            "category": category,
            "team": team,
            "rule": rule_id,
            "table_a": ta,
            "field_a": fa,
            "raw_a": a.get(fa, ""),
            "status_a": sa,
            "table_b": tb,
            "field_b": fb,
            "raw_b": b.get(fb, ""),
            "status_b": sb,
            "difference": "",
        }

        if "INVALID" in (sa, sb):
            status = "INVALID_VALUE"

        elif "ABSENT_COLUMN" in (sa, sb):
            status = "COLUMN_UNAVAILABLE"

        elif sa == sb == "BLANK":
            status = "BOTH_BLANK"

        elif sa == sb == "PRESENT":
            summary["numeric_comparisons"] += 1

            if va == vb:
                status = "MATCH"
            else:
                status = "VALUE_MISMATCH"
                record["difference"] = va - vb

        else:
            status = "RECOVERY_CANDIDATE"

            if sa == "BLANK":
                target_table, target_field = ta, fa
                source_table, source_field = tb, fb
                candidate = vb
            else:
                target_table, target_field = tb, fb
                source_table, source_field = ta, fa
                candidate = va

            recoveries.append({
                "season": year,
                "category": category,
                "team": team,
                "target_table": target_table,
                "target_field": target_field,
                "source_table": source_table,
                "source_field": source_field,
                "candidate_value": candidate,
                "rule": rule_id,
                "status": "PENDING_VERIFICATION",
            })

        summary[status] += 1
        rule_summary[(rule_id, status)] += 1

        if status != "MATCH":
            record["issue"] = status
            findings.append(record)


def write_csv(filename, rows, columns):
    path = REPORTS / filename

    with path.open("w", encoding="utf-8", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=columns)
        writer.writeheader()
        writer.writerows(rows)

    print(f"Report: {path}")


def main():
    for year in YEARS:
        before = len(findings)
        before_recoveries = len(recoveries)

        for category in CATEGORIES:
            tables = {
                table: load_table(year, category, table)
                for table in TABLES
            }

            for rule in RULES:
                compare(year, category, rule, tables)

        print(
            f"{year}: "
            f"{len(findings) - before:,} non-matches; "
            f"{len(recoveries) - before_recoveries:,} "
            f"recovery candidates"
        )

    print("\n========== CROSS-TABLE SUMMARY ==========")

    for metric, count in sorted(summary.items()):
        print(f"{metric:<32} {count:>10,}")

    print("\n========== RULE SUMMARY ==========")

    for (rule, status), count in sorted(rule_summary.items()):
        print(f"{rule:<55} {status:<24} {count:>8,}")

    write_csv(
        "audit_cross_table.csv",
        findings,
        [
            "season", "category", "team", "rule", "issue",
            "table_a", "field_a", "raw_a", "status_a",
            "table_b", "field_b", "raw_b", "status_b",
            "difference",
        ]
    )

    write_csv(
        "audit_cross_table_recoveries.csv",
        recoveries,
        [
            "season", "category", "team",
            "target_table", "target_field",
            "source_table", "source_field",
            "candidate_value", "rule", "status",
        ]
    )

    write_csv(
        "audit_cross_table_structural.csv",
        structural_issues,
        ["season", "category", "table", "issue", "detail"]
    )

    write_csv(
        "audit_cross_table_summary.csv",
        [
            {"rule": rule, "status": status, "count": count}
            for (rule, status), count
            in sorted(rule_summary.items())
        ],
        ["rule", "status", "count"]
    )


if __name__ == "__main__":
    main()

