"""Render the monthly customer experience report from the validated JSON outputs."""

import argparse
import calendar
import csv
import hashlib
import json
from collections import defaultdict
from datetime import date, timedelta
from decimal import Decimal, InvalidOperation
from html import escape
from math import isfinite
from pathlib import Path
from string import Template

from quantitative import STARS, json_number, metrics
from theme_statistics import SENTIMENTS, calculate, percent

ROOT = Path(__file__).resolve().parents[1]
TEMPLATE = Path("templates/monthly_customer_experience.html")
COMPARISONS = (
    ("total_reviews", "Review count", ""),
    ("average_rating", "Average star rating", " stars"),
    ("low_rating_percentage_points", "1–2-star share", " pp"),
)


def read_json(path):
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError) as error:
        raise ValueError(f"Cannot read {path}: {error}") from error


def month_date(month):
    parsed = date.fromisoformat(f"{month}-01")
    if parsed.isoformat()[:7] != month:
        raise ValueError("Use a reporting month in YYYY-MM format.")
    return parsed


def period(month):
    parsed = month_date(month)
    return f"{calendar.month_name[parsed.month]} {parsed.year}"


def load_inputs(root, month, first_month):
    paths = [root / "outputs" / f"{name}_{month}.json"
             for name in ("quantitative", "sentiment", "theme_statistics")]
    quantitative, sentiment, statistics = [read_json(path) for path in paths]
    registry_path = root / "config/approved_themes.json"
    registry = read_json(registry_path)
    if any(item["month"] != month for item in (quantitative, sentiment, statistics)):
        raise ValueError(f"All three monthly JSON files must report {month}.")
    fingerprint = sentiment["approved_themes"].get("sha256")
    if fingerprint and hashlib.sha256(registry_path.read_bytes()).hexdigest() != fingerprint:
        raise ValueError("The approved registry does not match the validated sentiment file.")

    verified = calculate(sentiment, registry)
    for key in ("theme_version", "coverage", "themes"):
        if statistics[key] != verified[key]:
            raise ValueError(f"Theme statistics do not reconcile to the classifications ({key}).")
    if quantitative["metrics"] != {key: json_number(value) for key, value in metrics(quantitative).items()}:
        raise ValueError("Quantitative metrics do not reconcile to the rating counts.")
    if quantitative["metrics"]["total_reviews"] != statistics["coverage"]["reviews_processed"]:
        raise ValueError("The quantitative and sentiment review totals differ.")
    if quantitative["source_csv"] != sentiment["source"]["csv"]:
        raise ValueError("The quantitative and sentiment files identify different source CSVs.")
    if quantitative["quality"]["exact_duplicate_rows_excluded"] != len(sentiment["excluded_duplicate_review_ids"]):
        raise ValueError("Duplicate exclusions do not reconcile.")

    previous = quantitative["previous_month"]
    expected_previous = (month_date(month) - timedelta(days=1)).isoformat()[:7]
    if previous is not None and (previous != expected_previous or first_month):
        raise ValueError("The comparison must name the immediately preceding month and cannot be used with --first-reporting-month.")
    for key, _, _ in COMPARISONS:
        value = quantitative["month_to_month_changes"][key]
        if value is not None and (previous is None or type(value) not in (int, float) or not isfinite(value)):
            raise ValueError(f"Invalid month-to-month change for {key}.")
    return quantitative, sentiment, statistics


def percentage(value):
    return "N/A" if value is None else f"{value:.2f}%"


def card(label, value, detail=""):
    return f'<div class="card">{escape(label)}<strong>{escape(value)}</strong><small>{escape(detail)}</small></div>'


def bar(label, count, denominator):
    share = percentage(percent(count, denominator))
    return (f'<div class="bar-row"><span>{escape(label)}</span>'
            f'<meter min="0" max="{denominator or 1}" value="{count}" aria-label="{escape(label)}"></meter>'
            f'<span>{count:,} <small>({share})</small></span></div>')


def theme_bar(theme, review_count):
    name = escape(theme["name"])
    count = theme["review_count"]
    share = percentage(theme["review_percent"])
    return (
        f'<li class="theme-row"><span>{name}</span>'
        f'<meter min="0" max="{review_count or 1}" value="{count}" aria-label="{name}"></meter>'
        f'<span class="theme-value">{count:,} <small>({share})</small></span></li>'
    )


def sentiment_count(theme, label):
    return theme["sentiment_distribution"][label]["count"]


def findings(themes):
    notes = []
    for label in ("positive", "negative"):
        top = sorted(themes, key=lambda t: (-sentiment_count(t, label), t["name"]))
        items = [f'{t["name"]} ({sentiment_count(t, label):,})'
                 for t in top[:3] if sentiment_count(t, label)]
        if items:
            notes.append(f"Most frequent {label} topics by classification count: {', '.join(items)}.")
    rates = sorted(
        (t for t in themes if sentiment_count(t, "negative")),
        key=lambda t: (-t["sentiment_distribution"]["negative"]["percent"], t["name"]),
    )
    if rates:
        items = [f'{t["name"]} ({percentage(t["sentiment_distribution"]["negative"]["percent"])}, '
                 f'{sentiment_count(t, "negative")}/{t["review_count"]})' for t in rates[:3]]
        notes.append(f"Highest negative shares within a theme: {', '.join(items)}. Small theme counts can yield volatile percentages.")
    return "".join(f"<p>{escape(note)}</p>" for note in notes)


def executive_summary(quantitative, top_theme, positive_count, total):
    q = quantitative["metrics"]
    month = period(quantitative["month"])
    if not q["total_reviews"]:
        return f"No unique reviews were available for {month}."
    summary = f'The {month} analysis covered {q["total_reviews"]:,} unique customer reviews'
    if q["average_rating"] is not None:
        summary += f', with an average rating of {q["average_rating"]:.2f} out of 5 stars'
    sentences = [summary + "."]
    if q["valid_ratings"]:
        sentences.append(
            f'Of the rated reviews, {q["low_rating_count"]:,} ({percentage(q["low_rating_percent"])}) '
            'received one or two stars.'
        )
    if top_theme:
        sentences.append(
            f'{top_theme["name"]} was the most frequently discussed theme, appearing in '
            f'{top_theme["review_count"]:,} reviews ({percentage(top_theme["review_percent"])}).'
        )
    if total:
        sentences.append(
            f'Overall, {percentage(percent(positive_count, total))} of the {total:,} '
            'review–theme sentiment classifications were positive.'
        )

    changes = quantitative["month_to_month_changes"]
    observations = []
    for key, label, unit, precision in (
        ("total_reviews", "review count", "", ",d"),
        ("average_rating", "average rating", " stars", ".2f"),
        ("low_rating_percentage_points", "share of one- or two-star ratings", " percentage points", ".2f"),
    ):
        change = changes[key]
        if change is None:
            continue
        amount = format(abs(change), precision)
        direction = "rose" if change > 0 else "fell"
        observations.append(
            f"the {label} {direction} by {amount}{unit}" if float(amount.replace(",", "")) else
            f"the {label} held steady"
        )
    if observations:
        comparison = " and ".join(observations) if len(observations) < 3 else (
            ", ".join(observations[:-1]) + ", and " + observations[-1]
        )
        sentences.append(f'Compared with {period(quantitative["previous_month"])}, {comparison}.')
    return " ".join(sentences)


def evidence_card(theme, label, review_id, passages):
    quotes = "".join(
        f'<div class="quote"><small>From {escape(p["field"])}</small>'
        f'<blockquote>{escape(p["passage"])}</blockquote></div>' for p in passages
    )
    return (
        f'<article class="review-card"><div class="review-meta"><h4>{escape(theme)}</h4>'
        f'<small>Review {escape(review_id)} · {label.title()}</small></div>{quotes}</article>'
    )


def evidence_cards(sentiment, ranked):
    examples = defaultdict(list)
    for review in sentiment["reviews"]:
        unresolved = bool(review.get("uncertainties"))
        for item in review["classifications"]:
            passages = item["supporting_passages"]
            if not passages or any(
                p["field"] not in {"title", "text"} or not p["passage"].strip() for p in passages
            ):
                raise ValueError(f"Missing or invalid supporting evidence for {review['review_id']}.")
            examples[item["theme_id"], item["sentiment"]].append(
                (review["review_id"], passages, unresolved)
            )

    groups = []
    for label in SENTIMENTS:
        # Cover distinct themes, using the most common for each sentiment first.
        themes = sorted(ranked, key=lambda t: (-sentiment_count(t, label), t["name"]))
        cards = []
        used_reviews = set()
        for theme in themes:
            candidates = [x for x in examples[theme["theme_id"], label] if x[0] not in used_reviews]
            if not candidates:
                continue
            target_length = {"neutral": 30, "mixed": 125}.get(label, 90)
            review_id, passages, _ = min(candidates, key=lambda x: (
                x[2],
                label == "mixed" and len({p["passage"] for p in x[1]}) < 2,
                abs(sum(len(p["passage"]) for p in x[1]) - target_length),
                x[0],
            ))
            if label == "neutral":
                # Use descriptive evidence rather than statements deferring a judgment.
                descriptive = [
                    x for x in candidates if not any(
                        phrase in p["passage"].casefold()
                        for p in x[1]
                        for phrase in ("no idea", "too early", "hoping", "falta comprobar")
                    )
                ]
                if not descriptive:
                    continue
                review_id, passages, _ = min(descriptive, key=lambda x: (
                    x[2], abs(sum(len(p["passage"]) for p in x[1]) - target_length), x[0]
                ))
            used_reviews.add(review_id)
            cards.append(evidence_card(theme["name"], label, review_id, passages))
            if len(cards) == 2:
                break
        content = ('<div class="review-grid">' + "".join(cards) + '</div>' if cards else
                   f'<p class="note">No suitable validated {label} examples are available for this month.</p>')
        groups.append(
            f'<div class="evidence-group {label}" aria-labelledby="evidence-{label}">'
            f'<h3 id="evidence-{label}">{label.title()}</h3>{content}</div>'
        )
    return "".join(groups)


def explorer_review(review_id, row, classifications, theme_names):
    raw_rating = row["rating"].strip()
    try:
        rating = Decimal(raw_rating)
    except InvalidOperation:
        rating = None
    valid = rating is not None and rating.is_finite() and rating in STARS
    rating_key = str(int(rating)) if valid else ""
    rating_text = (
        f"{rating_key} / 5 stars" if valid else
        f"Rating unavailable (source value: {raw_rating})" if raw_rating else "Rating unavailable"
    )
    tags = "".join(
        f'<li data-theme="{escape(item["theme_id"])}" data-sentiment="{item["sentiment"]}">'
        f'{escape(theme_names[item["theme_id"]])} · {item["sentiment"].title()}</li>'
        for item in classifications
    )
    themes = (
        f'<ul class="explorer-tags" aria-label="Theme classifications">{tags}</ul>'
        if tags else '<p class="note">No classified theme</p>'
    )
    return (
        f'<article class="explorer-review" data-review-id="{escape(review_id)}" data-rating="{rating_key}">'
        f'<p class="explorer-meta"><strong>{escape(review_id)}</strong><span>{escape(rating_text)}</span></p>'
        f'<h3 class="explorer-title">{escape(row["title"])}</h3>'
        f'<p class="explorer-text">{escape(row["text"])}</p>{themes}</article>'
    )


def review_explorer(root, sentiment, themes):
    """Join retained CSV records to the validated classifications by original record number."""
    source = sentiment["source"]
    path = root / source["csv"]
    if hashlib.sha256(path.read_bytes()).hexdigest() != source["sha256"]:
        raise ValueError(f"The CSV does not match the validated sentiment source: {path}")

    reviews = {r["review_id"]: r["classifications"] for r in sentiment["reviews"]}
    theme_names = {theme["theme_id"]: theme["name"] for theme in themes}
    seen = set()
    retained = set()
    duplicates = set()
    cards = []
    with path.open(encoding="utf-8-sig", newline="") as handle:
        reader = csv.reader(handle, strict=True)
        columns = next(reader, [])
        if not {"title", "text", "rating"}.issubset(columns):
            raise ValueError(f"Missing title, text, or rating column in {path}.")
        for index, record in enumerate(reader, 1):
            review_id = f"R{index}"
            key = tuple(record)
            if key in seen:
                duplicates.add(review_id)
                continue
            seen.add(key)
            if review_id not in reviews or len(record) != len(columns):
                raise ValueError(f"CSV record {review_id} does not match the validated reviews.")
            retained.add(review_id)
            cards.append(explorer_review(review_id, dict(zip(columns, record)), reviews[review_id], theme_names))

    if retained != reviews.keys() or duplicates != set(sentiment["excluded_duplicate_review_ids"]):
        raise ValueError("CSV review IDs or exact duplicates do not match the validated sentiment data.")
    theme_options = "".join(
        f'<option value="{escape(theme_id)}">{escape(name)}</option>'
        for theme_id, name in theme_names.items()
    )
    return "".join(cards), theme_options


def render(root, month, first_month=False):
    quantitative, sentiment, stats = load_inputs(root, month, first_month)
    q = quantitative["metrics"]
    quality = quantitative["quality"]
    c = stats["coverage"]
    unique = c["reviews_processed"]
    total = c["total_classifications"]
    themes = stats["themes"]
    ranked = sorted(themes, key=lambda t: (-t["review_count"], t["name"]))
    overall = {label: sum(sentiment_count(theme, label) for theme in themes) for label in SENTIMENTS}
    average = "N/A" if q["average_rating"] is None else f'{q["average_rating"]:.2f} / 5'
    summary = executive_summary(quantitative, ranked[0] if ranked and ranked[0]["review_count"] else None, overall["positive"], total)

    comparisons = []
    for key, name, unit in COMPARISONS:
        value = quantitative["month_to_month_changes"][key]
        if value is None:
            display = "N/A — first reporting month" if first_month else "N/A — comparison unavailable"
        else:
            display = f"{value:+,d}" if key == "total_reviews" else f"{value:+.2f}{unit}"
        comparisons.append(f'<tr><th scope="row">{name}</th><td>{display}</td></tr>')

    review_cards, theme_options = review_explorer(root, sentiment, themes)
    duplicates = quality["exact_duplicate_rows_excluded"]
    duplicate_label = "duplicate" if duplicates == 1 else "duplicates"
    previous_month = quantitative["previous_month"]
    review_change = quantitative["month_to_month_changes"]["total_reviews"]
    sample_note = ""
    if previous_month and review_change is not None and review_change < 0:
        previous_count = unique - review_change
        current_name = calendar.month_name[month_date(month).month]
        previous_name = calendar.month_name[month_date(previous_month).month]
        sample_note = (
            f"<li>{current_name} contains only {unique:,} unique reviews compared with "
            f"{previous_count:,} in {previous_name}. The differences describe the supplied "
            "samples and should not be interpreted as evidence of a long-term trend.</li>\n"
        )

    values = {
        "period": period(month),
        "reviews": f"{unique:,}",
        "summary": escape(summary),
        "metrics": card("Unique reviews", f"{unique:,}")
        + card("Average star rating", average, f'{q["valid_ratings"]:,} valid ratings')
        + card("1–2-star reviews", f'{q["low_rating_count"]:,}', f'{percentage(q["low_rating_percent"])} of rated reviews'),
        "rating_chart": "".join(bar(f"{star} {'star' if star == 1 else 'stars'}", quality["rating_counts"][str(star)], q["valid_ratings"]) for star in range(1, 6)),
        "comparison_period": f' vs {period(quantitative["previous_month"])}' if quantitative["previous_month"] else "",
        "comparisons": "".join(comparisons),
        "theme_chart": "".join(theme_bar(t, unique) for t in ranked),
        "coverage_summary": f'{c["reviews_classified"]:,} reviews produced {total:,} review–theme classifications. '
        f'{c["reviews_with_multiple_themes"]:,} reviews had multiple themes and {c["reviews_without_classification"]:,} had no classified theme.',
        "sentiment_cards": "".join(card(label.title(), f"{count:,}", percentage(percent(count, total))) for label, count in overall.items()),
        "sentiment_findings": findings(themes),
        "evidence": evidence_cards(sentiment, ranked),
        "theme_version": escape(str(stats["theme_version"])),
        "data_quality": f'{quality["input_rows"]:,} source records yielded {unique:,} unique reviews after excluding '
        f'{duplicates:,} exact {duplicate_label}. There were '
        f'{q["valid_ratings"]:,} valid ratings. Missing ratings: {quality["missing_ratings"]:,}; invalid ratings: {quality["invalid_ratings"]:,}.',
        "sample_note": sample_note,
        "source_csv": escape(sentiment["source"]["csv"]),
        "explorer_cards": review_cards,
        "explorer_theme_options": theme_options,
    }
    return Template((root / TEMPLATE).read_text(encoding="utf-8")).substitute(values)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("month", metavar="YYYY-MM")
    parser.add_argument("--first-reporting-month", action="store_true",
                        help="Label missing comparisons for the first report in the series")
    args = parser.parse_args()
    try:
        month_date(args.month)
        report = render(ROOT, args.month, args.first_reporting_month)
        output = ROOT / "reports" / f"Monthly_Customer_Experience_Report_{args.month}.html"
        output.parent.mkdir(parents=True, exist_ok=True)
        output.write_text(report, encoding="utf-8")
    except (OSError, ValueError, KeyError, TypeError, AttributeError) as error:
        parser.error(f"Cannot generate report for {args.month}: {error}")
    print(output.relative_to(ROOT))


if __name__ == "__main__":
    main()
