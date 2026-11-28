"""Calculate monthly review metrics using only the Python standard library.

Run with INPUT.csv --output RESULTS.json, optionally adding --previous PRIOR.json.
Use --month YYYY-MM to check the expected month or to label an empty CSV.
Exact duplicate records are counted once. Missing or invalid ratings remain in
the review total and are excluded from rating-based denominators. Only whole
stars from 1 through 5 are valid. JSON retains unrounded values and uses null
for unavailable metrics. The printed summary rounds rates and averages to two
decimal places. Changes are current minus prior, with rates in percentage points.
"""

import argparse
import csv
import json
from collections import Counter
from datetime import date, datetime, timedelta
from decimal import Decimal, InvalidOperation
from fractions import Fraction
from pathlib import Path

COLUMNS = {
    "rating", "title", "text", "images", "asin", "parent_asin", "user_id",
    "timestamp", "helpful_vote", "verified_purchase", "review_date_utc",
}
STARS = tuple(range(1, 6))
RESULT_VERSION = 1


def analyze(path, expected_month):
    ratings = Counter({str(star): 0 for star in STARS})
    missing_fields = Counter()
    seen = set()
    input_rows = duplicates = missing_ratings = invalid_ratings = 0
    month = expected_month

    with path.open(encoding="utf-8-sig", newline="") as source:
        reader = csv.reader(source, strict=True)
        header = next(reader, [])
        if len(header) != len(set(header)) or not COLUMNS.issubset(header):
            raise ValueError("Expected unique headers with the beauty review CSV columns.")
        for record in reader:
            input_rows += 1
            if len(record) != len(header):
                raise ValueError(f"CSV record {input_rows} has an unexpected field count.")
            row = dict(zip(header, record))
            review_date = datetime.fromisoformat(row["review_date_utc"].replace("Z", "+00:00"))
            if review_date.utcoffset() != timedelta(0):
                raise ValueError(f"CSV record {input_rows} requires a UTC review date.")
            row_month = review_date.date().isoformat()[:7]
            month = month or row_month
            if row_month != month:
                raise ValueError(f"CSV record {input_rows} is from {row_month}, expected {month}.")

            key = tuple(record)
            if key in seen:
                duplicates += 1
                continue
            seen.add(key)
            missing_fields.update(column for column, value in row.items() if not value.strip())
            raw_rating = row["rating"].strip()
            if not raw_rating:
                missing_ratings += 1
                continue
            try:
                rating = Decimal(raw_rating)
            except InvalidOperation:
                rating = None
            if rating is not None and rating.is_finite() and rating in STARS:
                ratings[str(int(rating))] += 1
            else:
                invalid_ratings += 1

    if month is None:
        raise ValueError("Supply --month for a CSV without review records.")
    return {
        "schema_version": RESULT_VERSION,
        "month": month,
        "source_csv": str(path),
        "quality": {
            "input_rows": input_rows,
            "exact_duplicate_rows_excluded": duplicates,
            "missing_ratings": missing_ratings,
            "invalid_ratings": invalid_ratings,
            "missing_fields_in_accepted_reviews": dict(missing_fields),
            "rating_counts": dict(ratings),
        },
    }


def metrics(result):
    """Recompute exact metrics from validated counts, including for prior JSON."""
    if result["schema_version"] != RESULT_VERSION:
        raise ValueError("Unsupported results schema version.")
    quality = result["quality"]
    ratings = [quality["rating_counts"][str(star)] for star in STARS]
    rows = quality["input_rows"]
    duplicates = quality["exact_duplicate_rows_excluded"]
    missing = quality["missing_ratings"]
    invalid = quality["invalid_ratings"]
    if any(type(count) is not int or count < 0 for count in [*ratings, rows, duplicates, missing, invalid]):
        raise ValueError("Review and rating counts must be nonnegative integers.")

    total = rows - duplicates
    valid = sum(ratings)
    low = sum(ratings[:2])
    if total != valid + missing + invalid:
        raise ValueError("Accepted review and rating counts do not reconcile.")
    return {
        "total_reviews": total,
        "valid_ratings": valid,
        "average_rating": Fraction(sum(star * count for star, count in zip(STARS, ratings)), valid)
        if valid else None,
        "low_rating_count": low,
        "low_rating_percent": Fraction(100 * low, valid) if valid else None,
    }


def json_number(value):
    return float(value) if isinstance(value, Fraction) else value


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("input", type=Path)
    parser.add_argument("--month", metavar="YYYY-MM")
    parser.add_argument("--previous", type=Path, help="JSON output from the immediately prior month")
    parser.add_argument("--output", type=Path, required=True, help="Path for the results JSON")
    args = parser.parse_args()

    try:
        if args.month and date.fromisoformat(f"{args.month}-01").isoformat()[:7] != args.month:
            raise ValueError("--month must be in YYYY-MM format.")
        for source in filter(None, (args.input, args.previous)):
            if args.output.resolve() == source.resolve() or (
                args.output.exists() and args.output.samefile(source)
            ):
                raise ValueError("The output must be separate from the input files.")

        result = analyze(args.input, args.month)
        current = metrics(result)
        prior = {}
        previous_month = None
        if args.previous:
            previous = json.loads(args.previous.read_text(encoding="utf-8"))
            first_day = date.fromisoformat(f"{result['month']}-01")
            previous_month = (first_day - timedelta(days=1)).isoformat()[:7]
            if previous["month"] != previous_month:
                raise ValueError(f"Previous results must be for {previous_month}.")
            prior = metrics(previous)

        changes = {}
        for metric, label in (
            ("total_reviews", "total_reviews"),
            ("average_rating", "average_rating"),
            ("low_rating_count", "low_rating_count"),
            ("low_rating_percent", "low_rating_percentage_points"),
        ):
            before = prior.get(metric)
            now = current[metric]
            changes[label] = json_number(now - before) if now is not None and before is not None else None

        result["metrics"] = {key: json_number(value) for key, value in current.items()}
        result["previous_month"] = previous_month
        result["month_to_month_changes"] = changes
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(json.dumps(result, indent=2, allow_nan=False) + "\n", encoding="utf-8")
    except (OSError, ValueError, csv.Error, KeyError, TypeError) as error:
        parser.error(str(error))

    print(f"Monthly review metrics for {result['month']}")
    for metric, label, change_key, unit, change_unit in (
        ("total_reviews", "Total reviews", "total_reviews", "", ""),
        ("average_rating", "Average star rating", "average_rating", "", " stars"),
        ("low_rating_count", "1–2-star reviews", "low_rating_count", "", ""),
        ("low_rating_percent", "1–2-star share", "low_rating_percentage_points", "%", " pp"),
    ):
        value = result["metrics"][metric]
        delta = changes[change_key]
        display = "N/A" if value is None else f"{value:.2f}{unit}" if isinstance(value, float) else str(value)
        delta_display = "N/A" if delta is None else f"{delta:+.2f}{change_unit}" if isinstance(delta, float) else f"{delta:+d}"
        print(f"{label}: {display} (month-to-month change: {delta_display})")
    print(f"Valid ratings: {current['valid_ratings']} of {current['total_reviews']} reviews")


if __name__ == "__main__":
    main()
