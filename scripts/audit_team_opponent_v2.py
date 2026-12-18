
import csv
from pathlib import Path
from collections import Counter
from decimal import Decimal, InvalidOperation

ROOT = Path(__file__).resolve().parent.parent
DATA = ROOT / "data"
REPORTS = ROOT / "reports"
REPORT = REPORTS / "audit_team_opponent_v2.csv"
ZERO_REPORT = REPORTS / "audit_team_opponent_inferred_zeros_v2.csv"

TD_COMPONENTS = ("rushtd", "rectd", "prtd", "krtd", "frtd", "ditd", "otd")
ZERO_ELIGIBLE = {"prtd", "krtd", "frtd", "ditd", "otd"}
inferred_zeros = []

YEARS = range(1970, 2026)

# First-pass additive statistical fields.
TABLES = {
    "team_stats": (
        1970, [
            "points", "total_yards", "plays_offense",
            "turnovers", "fumbles_lost", "first_down",
            "pass_cmp", "pass_att", "pass_yds",
            "pass_td", "pass_int", "pass_fd",
            "rush_att", "rush_yds", "rush_td",
            "rush_fd", "penalties", "penalties_yds",
            "pen_fd"
        ]
    ),
    "passing": (
        1970, [
            "pass_cmp", "pass_att", "pass_yds",
            "pass_td", "pass_int", "pass_sacked",
            "pass_sacked_yds"
        ]
    ),
    "rushing": (
        1970, [
            "rush_att", "rush_yds", "rush_td"
        ]
    ),
    "team_scoring": (
        1970, [
            "rushtd", "rectd", "prtd", "krtd",
            "frtd", "ditd", "otd", "alltd",
            "two_pt_md", "two_pt_att", "def_two_pt",
            "xpm", "xpa", "fgm", "fga",
            "safety_md", "scoring"
        ]
    ),
    "kicking": (
        1970, ["fga", "fgm", "xpa", "xpm"]
    ),
    "punting": (
        1970, ["punt", "punt_yds", "punt_blocked"]
    ),
    "returns": (
        1970, [
            "punt_ret", "punt_ret_yds", "punt_ret_td",
            "kick_ret", "kick_ret_yds", "kick_ret_td"
        ]
    ),
    "team_conversions": (
        1972, [
            "third_down_att", "third_down_success",
            "fourth_down_att", "fourth_down_success",
            "red_zone_att", "red_zone_scores"
        ]
    ),
    "drives": (
        1998, ["drives", "play_count_tip"]
    )
}

issues = []
summary = Counter()
coverage = Counter()
excluded_rows = Counter()


def report(year, table, issue, field="",
           team="", opponent="", detail=""):

    issues.append({
        "season": year,
        "table": table,
        "issue": issue,
        "field": field,
        "team_value": team,
        "opponent_value": opponent,
        "detail": detail
    })

    summary[issue] += 1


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


def number(value):

    if value is None or not value.strip():
        return None

    try:
        result = Decimal(value.strip())

        if result.is_finite():
            return result

    except InvalidOperation:
        pass

    return None


def load_table(year, category, table):

    path = DATA / str(year) / category / (
        f"{year}_{table}.csv"
    )

    if not path.is_file():

        report(
            year, table, "MISSING_FILE",
            detail=str(path)
        )

        return None

    records = {}
    valid = True

    with path.open(
        encoding="utf-8-sig", newline=""
    ) as f:

        reader = csv.DictReader(f)

        required = {"season", "team", "ranker", "g"}

        if not required.issubset(reader.fieldnames or []):

            report(
                year, table, "MISSING_COLUMNS",
                detail=category
            )

            return None

        for row in reader:

            if None in row or any(
                value is None for value in row.values()
            ):

                report(
                    year, table, "MALFORMED_ROW",
                    detail=f"{category}: {reader.line_num}"
                )

                valid = False
                continue

            name = row["team"].strip()
            rank = number(row["ranker"])

            # Ranked rows represent candidate franchise
            # records. Exclude aggregate and summary rows.
            if (
                rank is None
                or rank <= 0
                or rank != rank.to_integral_value()
            ):

                excluded_rows[(category, name)] += 1
                continue

            if not name:

                report(
                    year, table, "EMPTY_TEAM_NAME",
                    detail=category
                )

                valid = False
                continue

            if name in records:

                report(
                    year, table, "DUPLICATE_TEAM",
                    detail=f"{category}: {name}"
                )

                valid = False
                continue

            if row["season"].strip() != str(year):

                report(
                    year, table, "INCORRECT_SEASON",
                    detail=f"{category}: {name}"
                )

                valid = False

            games = number(row["g"])

            if (
                games is None
                or games <= 0
                or games != games.to_integral_value()
            ):

                report(
                    year, table, "INVALID_GAMES",
                    detail=f"{category}: {name}"
                )

                valid = False

            records[name] = row

    expected = expected_teams(year)

    if len(records) != expected:

        report(
            year, table, "TEAM_COUNT_MISMATCH",
            field="team_count",
            team=expected,
            opponent=len(records),
            detail=f"{category}: expected vs observed"
        )

        valid = False

    coverage["files_loaded"] += 1
    coverage["team_rows"] += len(records)

    return records if valid else None


def zero_evidence(row):
    """Infer zeros only under the nonnegative additive TD identity."""
    total = number(row.get("alltd"))
    if total is None or total < 0 or total != total.to_integral_value():
        return set(), None
    known = Decimal(0)
    blanks = set()
    for field in TD_COMPONENTS:
        raw = row.get(field)
        if raw is not None and not raw.strip() and field in ZERO_ELIGIBLE:
            blanks.add(field)
            continue
        value = number(raw)
        if value is None or value < 0 or value != value.to_integral_value():
            return set(), None
        known += value
    return (blanks, known) if known == total else (set(), None)


def aggregate(records, field, year, category, table):
    total = Decimal(0)
    missing = []
    for name, row in records.items():
        value = number(row.get(field))
        if value is None and table == "team_scoring" and field in ZERO_ELIGIBLE:
            blanks, known = zero_evidence(row)
            if field in blanks:
                value = Decimal(0)
                coverage["blanks_inferred_zero"] += 1
                inferred_zeros.append({
                    "season": year, "category": category, "table": table,
                    "team": name, "field": field, "raw_value": row[field],
                    "inferred_value": 0, "known_td_sum": known,
                    "alltd": row["alltd"],
                    "rule": "nonnegative_td_components_sum_to_alltd"
                })
        if value is None:
            missing.append(name)
        else:
            total += value
    return total, missing


def reconcile(year, table, fields):

    coverage["table_pairs_attempted"] += 1

    offense = load_table(year, "team", table)
    defense = load_table(year, "opponent", table)

    if offense is None or defense is None:

        coverage["table_pairs_skipped"] += 1
        return

    if offense.keys() != defense.keys():

        report(
            year, table, "TEAM_SET_MISMATCH",
            detail=(
                f"Team only: "
                f"{sorted(offense.keys() - defense.keys())}; "
                f"Opponent only: "
                f"{sorted(defense.keys() - offense.keys())}"
            )
        )

        coverage["table_pairs_skipped"] += 1
        return

    games_valid = True

    for name in sorted(offense):

        team_games = number(offense[name]["g"])
        opp_games = number(defense[name]["g"])

        if team_games != opp_games:

            report(
                year, table, "GAMES_MISMATCH",
                "g", team_games, opp_games, name
            )

            games_valid = False

    if not games_valid:

        coverage["table_pairs_skipped"] += 1
        return

    coverage["table_pairs_reconciled"] += 1

    for field in fields:

        team_total, team_missing = aggregate(
            offense, field, year, "team", table
        )

        opp_total, opp_missing = aggregate(
            defense, field, year, "opponent", table
        )

        if team_missing or opp_missing:

            coverage["fields_skipped"] += 1

            # Entirely unavailable fields are recorded
            # as coverage gaps, not statistical errors.
            if (
                len(team_missing) == len(offense)
                and len(opp_missing) == len(defense)
            ):

                coverage["fields_unavailable"] += 1
                continue

            report(
                year, table, "INCOMPLETE_FIELD",
                field,
                detail=(
                    f"Team missing: {team_missing}; "
                    f"Opponent missing: {opp_missing}"
                )
            )

            continue

        coverage["fields_checked"] += 1

        if team_total != opp_total:

            report(
                year, table, "LEAGUE_IMBALANCE",
                field, team_total, opp_total,
                f"Difference: {team_total - opp_total}"
            )

        else:

            coverage["fields_balanced"] += 1


if not DATA.is_dir():
    raise SystemExit(f"Data directory not found: {DATA}")
REPORTS.mkdir(parents=True, exist_ok=True)

for year in YEARS:

    before = len(issues)

    for table, (first_year, fields) in TABLES.items():

        if year < first_year:
            continue

        reconcile(year, table, fields)

    count = len(issues) - before

    status = (
        "PASS" if count == 0
        else f"{count} findings"
    )

    print(f"{year}: {status}")


columns = [
    "season", "table", "issue", "field",
    "team_value", "opponent_value", "detail"
]

with REPORT.open(
    "w", encoding="utf-8", newline=""
) as f:

    writer = csv.DictWriter(f, fieldnames=columns)
    writer.writeheader()
    writer.writerows(issues)


print("\n========== AUDIT SUMMARY ==========")

for issue, count in sorted(summary.items()):

    print(f"{issue:<30} {count:>10,}")


print("\n========== VALIDATION COVERAGE ==========")

for metric, count in sorted(coverage.items()):

    print(f"{metric:<30} {count:>10,}")


print("\n========== EXCLUDED ROWS ==========")

for (category, name), count in sorted(
    excluded_rows.items()
):

    print(
        f"{category:<12} "
        f"{name:<30} {count:>8,}"
    )


print(f"\nTotal audit findings: {len(issues):,}")
print(f"Detailed report: {REPORT}")


with ZERO_REPORT.open("w", encoding="utf-8", newline="") as f:
    writer = csv.DictWriter(f, fieldnames=[
        "season", "category", "table", "team", "field", "raw_value",
        "inferred_value", "known_td_sum", "alltd", "rule"
    ])
    writer.writeheader()
    writer.writerows(inferred_zeros)
print(f"Inferred zero cells: {len(inferred_zeros):,}")
print(f"Inference report: {ZERO_REPORT}")
