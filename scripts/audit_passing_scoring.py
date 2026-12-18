
import csv
from pathlib import Path
from collections import Counter
from decimal import Decimal, InvalidOperation

ROOT = Path(__file__).resolve().parent
DATA = ROOT / "data"
REPORT = ROOT / "audit_passing_scoring.csv"

YEARS = range(1970, 2026)
CATEGORIES = ["passing", "scoring"]

issues = []
summary = Counter()
record_counts = Counter()
missing_ids = Counter()
skipped_checks = Counter()
completed_checks = Counter()

TOLERANCE = Decimal("0.050001")


def report(year, category, issue, key="",
           field="", expected="", actual=""):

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


def number(row, field):

    value = row.get(field, "").strip()

    if not value:
        return None

    try:
        result = Decimal(value)

        if result.is_finite():
            return result

    except InvalidOperation:
        pass

    return None


def identity(row):

    return (
        row["name_display"].strip(),
        row["team_name_abbr"].strip(),
        row["age"].strip()
    )


def check_value(year, category, key, row,
                field, expected, tolerance=Decimal(0)):

    actual = number(row, field)

    if expected is None or actual is None:
        skipped_checks[(category, field)] += 1
        return

    completed_checks[(category, field)] += 1

    if abs(expected - actual) > tolerance:

        report(
            year, category, "INVALID_VALUE",
            key, field, round(expected, 6), actual
        )


def check_ratio(year, category, key, row,
                field, numerator, denominator,
                multiplier=1, tolerance=TOLERANCE):

    if (
        numerator is None
        or denominator is None
        or denominator <= 0
    ):
        skipped_checks[(category, field)] += 1
        return

    expected = numerator / denominator * multiplier

    check_value(
        year, category, key, row,
        field, expected, tolerance
    )


def check_limit(year, category, key,
                field, value, maximum):

    if value is None or maximum is None:
        return

    if value > maximum:

        report(
            year, category, "LOGICAL_CONSTRAINT",
            key, field, f"<= {maximum}", value
        )


def check_numeric_fields(year, category, key,
                         row, fields):

    for field in fields:

        if field not in row:
            continue

        raw = row[field].strip()

        if raw and number(row, field) is None:

            report(
                year, category, "NONNUMERIC_VALUE",
                key, field, "Numeric or blank", raw
            )


def check_counts(year, category, key, row, fields):

    for field in fields:

        value = number(row, field)

        if value is None:
            continue

        if value < 0 or value != value.to_integral_value():

            report(
                year, category, "INVALID_COUNT",
                key, field,
                "Nonnegative integer", value
            )


def passer_rating(cmp, att, yds, td, interceptions):

    if None in (cmp, att, yds, td, interceptions):
        return None

    if att <= 0:
        return None

    def clamp(value):
        return max(
            Decimal(0),
            min(Decimal("2.375"), value)
        )

    a = clamp(
        (cmp / att - Decimal("0.3")) * 5
    )

    b = clamp(
        (yds / att - 3) * Decimal("0.25")
    )

    c = clamp(
        td / att * 20
    )

    d = clamp(
        Decimal("2.375") - interceptions / att * 25
    )

    return (a + b + c + d) / 6 * 100


def validate_passing(year, key, row):

    category = "passing"

    count_fields = [
        "games", "games_started",
        "pass_cmp", "pass_att", "pass_td",
        "pass_int", "pass_sacked",
        "pass_sacked_yds", "pass_first_down",
        "comebacks", "gwd"
    ]

    numeric_fields = count_fields + [
        "age", "pass_yds", "pass_long",
        "pass_cmp_pct", "pass_td_pct",
        "pass_int_pct", "pass_success",
        "pass_yds_per_att", "pass_yds_per_cmp",
        "pass_yds_per_g", "pass_rating",
        "pass_adj_yds_per_att", "pass_sacked_pct",
        "pass_net_yds_per_att",
        "pass_adj_net_yds_per_att", "qbr"
    ]

    check_numeric_fields(
        year, category, key, row, numeric_fields
    )

    check_counts(
        year, category, key, row, count_fields
    )

    cmp = number(row, "pass_cmp")
    att = number(row, "pass_att")
    yds = number(row, "pass_yds")
    td = number(row, "pass_td")
    interceptions = number(row, "pass_int")
    sacks = number(row, "pass_sacked")
    sack_yds = number(row, "pass_sacked_yds")
    games = number(row, "games")
    starts = number(row, "games_started")

    check_limit(
        year, category, key, "pass_cmp", cmp, att
    )

    check_limit(
        year, category, key, "pass_td", td, cmp
    )

    check_limit(
        year, category, key, "pass_int",
        interceptions, att
    )

    check_limit(
        year, category, key, "games_started",
        starts, games
    )

    if None not in (cmp, interceptions, att):

        check_limit(
            year, category, key,
            "pass_cmp + pass_int",
            cmp + interceptions, att
        )

    ratios = [
        ("pass_cmp_pct", cmp, att, 100),
        ("pass_td_pct", td, att, 100),
        ("pass_int_pct", interceptions, att, 100),
        ("pass_yds_per_att", yds, att, 1),
        ("pass_yds_per_cmp", yds, cmp, 1),
        ("pass_yds_per_g", yds, games, 1)
    ]

    for field, numerator, denominator, multiplier in ratios:

        check_ratio(
            year, category, key, row,
            field, numerator, denominator, multiplier
        )

    # Adjusted yards per attempt.
    adjusted = None

    if None not in (yds, td, interceptions):
        adjusted = yds + 20 * td - 45 * interceptions

    check_ratio(
        year, category, key, row,
        "pass_adj_yds_per_att", adjusted, att,
        tolerance=TOLERANCE
    )

    # Sack-related statistics.
    dropbacks = None
    net_yards = None
    adjusted_net = None

    if None not in (att, sacks):
        dropbacks = att + sacks

    if None not in (yds, sack_yds):
        net_yards = yds - sack_yds

    if None not in (adjusted, sack_yds):
        adjusted_net = adjusted - sack_yds

    check_ratio(
        year, category, key, row,
        "pass_sacked_pct", sacks, dropbacks,
        multiplier=100,
        tolerance=TOLERANCE
    )

    check_ratio(
        year, category, key, row,
        "pass_net_yds_per_att", net_yards, dropbacks,
        tolerance=TOLERANCE
    )

    check_ratio(
        year, category, key, row,
        "pass_adj_net_yds_per_att",
        adjusted_net, dropbacks,
        tolerance=TOLERANCE
    )

    # Standard NFL passer rating.
    rating = passer_rating(
        cmp, att, yds, td, interceptions
    )

    check_value(
        year, category, key, row,
        "pass_rating", rating, TOLERANCE
    )


def validate_scoring(year, key, row):

    category = "scoring"

    td_fields = [
        "rush_td",
        "rec_td",
        "punt_ret_td",
        "kick_ret_td",
        "fumbles_rec_td",
        "def_int_td",
        "other_td"
    ]

    count_fields = td_fields + [
        "games", "games_started", "total_td",
        "two_pt_md", "def_two_pt",
        "xpm", "xpa", "fgm", "fga",
        "safety_md", "scoring"
    ]

    check_numeric_fields(
        year, category, key, row,
        count_fields + ["age", "points_per_g"]
    )

    check_counts(
        year, category, key, row, count_fields
    )

    components = [
        number(row, field) for field in td_fields
    ]

    expected_td = None

    if None not in components:
        expected_td = sum(components)

    check_value(
        year, category, key, row,
        "total_td", expected_td
    )

    td = number(row, "total_td")
    fg = number(row, "fgm")
    xp = number(row, "xpm")
    safety = number(row, "safety_md")
    games = number(row, "games")
    starts = number(row, "games_started")
    points = number(row, "scoring")

    # Structural zeros for rules not yet introduced.
    # Do not convert ordinary missing data into zero.
     # Historical conversion reporting conventions.
    two_pt = (
        Decimal(0)
        if year < 1994
        else number(row, "two_pt_md")
    )

    def_two_pt = (
        Decimal(0)
        if year < 2015
        else number(row, "def_two_pt")
    )

    # Defensive conversions were included in two_pt_md
    # from 2015 through 2017 in our source dataset.
    if 2015 <= year <= 2017:

        check_limit(
            year, category, key,
            "def_two_pt", def_two_pt, two_pt
        )

    # Only count defensive conversions separately
    # beginning with the 2018 reporting convention.
    additional_def_points = Decimal(0)

    if year >= 2018:

        if def_two_pt is not None:
            additional_def_points = 2 * def_two_pt
        else:
            additional_def_points = None

    expected_points = None

    if None not in (
        td, fg, xp, safety,
        two_pt, additional_def_points
    ):

        expected_points = (
            6 * td
            + 3 * fg
            + xp
            + 2 * safety
            + 2 * two_pt
            + additional_def_points
        )

    check_value(
        year, category, key, row,
        "scoring", expected_points
    )

    check_ratio(
        year, category, key, row,
        "points_per_g", points, games
    )

    check_limit(
        year, category, key,
        "fgm", fg, number(row, "fga")
    )

    check_limit(
        year, category, key,
        "xpm", xp, number(row, "xpa")
    )

    check_limit(
        year, category, key,
        "games_started", starts, games
    )


def audit_file(year, category):

    path = DATA / str(year) / category / (
        f"{year}_{category}.csv"
    )

    if not path.is_file():

        report(year, category, "MISSING_FILE")
        return

    keys = Counter()

    with path.open(
        encoding="utf-8-sig", newline=""
    ) as f:

        reader = csv.DictReader(f)

        for row in reader:

            if None in row or any(
                value is None for value in row.values()
            ):

                report(
                    year, category, "MALFORMED_ROW",
                    reader.line_num
                )

                continue

            # Aggregate records are not player records.
            if row["name_display"].strip() == "League Average":
                continue

            key = identity(row)

            keys[key] += 1
            record_counts[category] += 1

            if not all(key):

                report(
                    year, category,
                    "INCOMPLETE_IDENTITY", key
                )

            if row["season"].strip() != str(year):

                report(
                    year, category, "INCORRECT_SEASON",
                    key, "season", year, row["season"]
                )

            if not row["player_id"].strip():
                missing_ids[category] += 1

            if category == "passing":
                validate_passing(year, key, row)

            elif category == "scoring":
                validate_scoring(year, key, row)

    for key, count in keys.items():

        if count > 1:

            report(
                year, category, "DUPLICATE_KEY",
                key, expected=1, actual=count
            )


for year in YEARS:

    before = len(issues)

    for category in CATEGORIES:
        audit_file(year, category)

    count = len(issues) - before

    status = "PASS" if count == 0 else f"{count} findings"

    print(f"{year}: {status}")


fields = [
    "season", "category", "issue", "record",
    "field", "expected", "actual"
]

with REPORT.open(
    "w", encoding="utf-8", newline=""
) as f:

    writer = csv.DictWriter(f, fieldnames=fields)
    writer.writeheader()
    writer.writerows(issues)


print("\n========== AUDIT SUMMARY ==========")

for issue, count in sorted(summary.items()):
    print(f"{issue:<30} {count:>10,}")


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


print("\n========== VALIDATION COVERAGE ==========")

print(
    f"{'CATEGORY':<12} {'FIELD':<30}"
    f"{'CHECKED':>10} {'SKIPPED':>10}"
)

all_checks = completed_checks.keys() | skipped_checks.keys()

for category, field in sorted(all_checks):

    checked = completed_checks[(category, field)]
    skipped = skipped_checks[(category, field)]

    print(
        f"{category:<12} {field:<30}"
        f"{checked:>10,} {skipped:>10,}"
    )


print(f"\nTotal records examined: {sum(record_counts.values()):,}")
print(f"Total mathematical checks: {sum(completed_checks.values()):,}")
print(f"Total skipped checks: {sum(skipped_checks.values()):,}")
print(f"Total audit findings: {len(issues):,}")
print(f"Detailed report: {REPORT}")

