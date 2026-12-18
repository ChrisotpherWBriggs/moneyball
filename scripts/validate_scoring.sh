python3 - <<'PY'
import csv
from pathlib import Path

print(f"{'YEAR':<6} {'PLAYER':<24} {'TEAM':<6}"
      f"{'TD':>5} {'2PT':>5} {'D2PT':>6}"
      f"{'PTS':>6} {'CALC A':>8} {'CALC B':>8}")

for year in range(2015, 2026):
    path = Path(f"data/{year}/scoring/{year}_scoring.csv")

    with path.open() as f:
        for row in csv.DictReader(f):

            if not row.get("def_two_pt", "").strip():
                continue

            if float(row["def_two_pt"]) <= 0:
                continue

            def n(field):
                return int(float(row.get(field) or 0))

            base = (
                6 * n("total_td")
                + 3 * n("fgm")
                + n("xpm")
                + 2 * n("safety_md")
            )

            a = base + 2 * n("two_pt_md")
            b = a + 2 * n("def_two_pt")

            print(
                f"{year:<6} "
                f"{row['name_display']:<24} "
                f"{row['team_name_abbr']:<6} "
                f"{n('total_td'):>5} "
                f"{n('two_pt_md'):>5} "
                f"{n('def_two_pt'):>6} "
                f"{n('scoring'):>6} "
                f"{a:>8} "
                f"{b:>8}"
            )
PY
