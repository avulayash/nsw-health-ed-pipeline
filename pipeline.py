"""Load NSW BHI emergency department data into a local SQLite warehouse."""

import argparse
from contextlib import closing
import json
from pathlib import Path
import re
import sqlite3
from urllib.parse import urlsplit


ROOT = Path(__file__).resolve().parent
DEFAULT_INPUT = ROOT / "data" / "bhi_ed_activity.json"
DEFAULT_DATABASE = ROOT / "output" / "nsw_health.sqlite"


def read_snapshot(path):
    reports = json.loads(path.read_text(encoding="utf-8"))
    quarters = {}
    triage = []

    for report in reports:
        source = report["source_url"]
        parsed_url = urlsplit(source)
        if parsed_url.scheme != "https" or parsed_url.hostname != "www.bhi.nsw.gov.au":
            raise ValueError("Each report needs an official HTTPS BHI source URL")

        for row in report["rows"]:
            quarter = row["quarter"]
            if not re.fullmatch(r"[1-9][0-9]{3}-Q[1-4]", quarter):
                raise ValueError(f"Invalid quarter {quarter!r}")
            if quarter in quarters:
                raise ValueError(f"Duplicate quarter {quarter}")

            arrivals = row["ambulance_arrivals"]
            attendances = row["attendances"]
            presentations = row["presentations"]
            counts = row["triage_counts"]
            if len(counts) != 5 or any(
                type(count) is not int or count < 0
                for count in (arrivals, attendances, presentations, *counts)
            ):
                raise ValueError(f"{quarter} needs nonnegative integer counts and five triage categories")
            if attendances == 0 or max(arrivals, presentations) > attendances:
                raise ValueError(f"{quarter} has inconsistent attendance totals")
            if sum(counts) != presentations:
                raise ValueError(f"{quarter} triage counts do not reconcile to presentations")

            quarters[quarter] = (quarter, arrivals, attendances, presentations, source)
            triage.extend((quarter, category, count) for category, count in enumerate(counts, 1))

    if not quarters:
        raise ValueError("The input snapshot contains no quarters")
    return quarters.values(), triage


def load_snapshot(input_path, database_path):
    quarters, triage = read_snapshot(input_path)
    database_path.parent.mkdir(parents=True, exist_ok=True)
    with closing(sqlite3.connect(database_path)) as db:
        db.execute("PRAGMA foreign_keys = ON")
        db.executescript((ROOT / "schema.sql").read_text(encoding="utf-8"))
        with db:
            db.execute("DELETE FROM ed_triage")
            db.execute("DELETE FROM ed_quarter")
            db.executemany("INSERT INTO ed_quarter VALUES (?, ?, ?, ?, ?)", quarters)
            db.executemany("INSERT INTO ed_triage VALUES (?, ?, ?)", triage)
    return len(quarters), len(triage)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input", type=Path, default=DEFAULT_INPUT)
    parser.add_argument("--database", type=Path, default=DEFAULT_DATABASE)
    args = parser.parse_args()

    try:
        quarters, triage = load_snapshot(args.input, args.database)
    except (OSError, sqlite3.Error, ValueError, KeyError, TypeError) as error:
        parser.exit(1, f"Load failed: {error}\n")

    print(f"Loaded {quarters} NSW quarters and {triage} triage records into {args.database}")


if __name__ == "__main__":
    main()
