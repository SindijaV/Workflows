"""Calculate theme coverage and sentiment distributions from monthly sentiment JSON."""

import argparse
import json
from collections import Counter
from datetime import date
from pathlib import Path

SENTIMENTS = ("positive", "negative", "neutral", "mixed")
DEFAULT_THEMES = Path(__file__).resolve().parents[1] / "config" / "approved_themes.json"


def percent(count, denominator):
    """Return an unrounded percentage, or None when the denominator is zero."""
    return 100 * count / denominator if denominator else None


def calculate(sentiment, registry):
    """Aggregate active classifications, with one entry per review and theme."""
    month = sentiment["month"]
    if date.fromisoformat(f"{month}-01").isoformat()[:7] != month:
        raise ValueError("Reporting month must be in YYYY-MM format.")
    version = registry["theme_version"]
    if registry["status"] != "approved" or sentiment["approved_themes"]["theme_version"] != version:
        raise ValueError("Use the approved theme registry version recorded in the sentiment file.")

    themes = registry["themes"]
    counts = {theme["id"]: Counter() for theme in themes}
    if not counts or len(counts) != len(themes):
        raise ValueError("The approved registry must contain unique theme IDs.")

    review_ids = set()
    excluded_ids = set(sentiment.get("excluded_duplicate_review_ids", []))
    coverage_by_theme_count = Counter()
    for review in sentiment["reviews"]:
        review_id = review["review_id"]
        if not isinstance(review_id, str) or not review_id.strip():
            raise ValueError("Each review must have a nonempty review ID.")
        if review_id in review_ids or review_id in excluded_ids:
            raise ValueError(f"Duplicate or excluded review ID: {review_id}")
        review_ids.add(review_id)

        seen_themes = set()
        for classification in review["classifications"]:
            theme_id = classification["theme_id"]
            label = classification["sentiment"]
            if theme_id not in counts:
                raise ValueError(f"Unapproved theme for {review_id}: {theme_id}")
            if theme_id in seen_themes:
                raise ValueError(f"Duplicate review–theme pair: {review_id}, {theme_id}")
            if label not in SENTIMENTS:
                raise ValueError(f"Invalid sentiment for {review_id}, {theme_id}: {label}")
            seen_themes.add(theme_id)
            counts[theme_id][label] += 1
        coverage_by_theme_count[len(seen_themes)] += 1

    review_count = len(review_ids)
    coverage = {
        "reviews_processed": review_count,
        "reviews_classified": review_count - coverage_by_theme_count[0],
        "reviews_with_multiple_themes": sum(n for k, n in coverage_by_theme_count.items() if k > 1),
        "reviews_without_classification": coverage_by_theme_count[0],
        "total_classifications": sum(k * n for k, n in coverage_by_theme_count.items()),
    }
    for key, value in sentiment.get("coverage", {}).items():
        if key in coverage and coverage[key] != value:
            raise ValueError(f"Sentiment coverage does not reconcile for {key}.")

    results = []
    for theme in themes:
        tally = counts[theme["id"]]
        mentions = sum(tally.values())
        results.append({
            "theme_id": theme["id"],
            "name": theme["name"],
            "review_count": mentions,
            "review_percent": percent(mentions, review_count),
            "sentiment_distribution": {
                label: {"count": tally[label], "percent": percent(tally[label], mentions)}
                for label in SENTIMENTS
            },
        })

    return {
        "schema_version": 1,
        "month": month,
        "theme_version": version,
        "coverage": coverage,
        "denominators": {
            "review_percent": "All unique reviews in the monthly sentiment file.",
            "sentiment_percent": "Reviews with a classification for that theme.",
            "note": "Reviews may mention multiple themes, so theme shares may sum to more than 100%.",
        },
        "themes": results,
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("sentiment", type=Path, help="Monthly sentiment JSON")
    parser.add_argument("--themes", type=Path, default=DEFAULT_THEMES, help="Approved theme registry JSON")
    parser.add_argument("--output", required=True, type=Path, help="Path for the statistics JSON")
    args = parser.parse_args()

    try:
        if args.output.suffix.lower() != ".json":
            raise ValueError("The output must have a .json extension.")
        for source in (args.sentiment, args.themes):
            if args.output.resolve() == source.resolve() or (
                args.output.exists() and args.output.samefile(source)
            ):
                raise ValueError("The output must be separate from the input files.")
        sentiment = json.loads(args.sentiment.read_text(encoding="utf-8"))
        registry = json.loads(args.themes.read_text(encoding="utf-8"))
        results = calculate(sentiment, registry)
        results["source"] = {"sentiment_json": str(args.sentiment), "approved_themes_json": str(args.themes)}
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(json.dumps(results, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    except (OSError, ValueError, KeyError, TypeError) as error:
        parser.error(str(error))

    print(f"Theme statistics for {results['month']} saved to {args.output}")


if __name__ == "__main__":
    main()
