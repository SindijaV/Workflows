# Monthly Customer Experience Reports

This project analyzes the supplied monthly product-review datasets and produces comparable reports with ratings, approved themes, sentiment evidence, and an offline review search.

## Open the final reports

Extract the ZIP and open either HTML file in a browser. Keep the extracted directory structure to reproduce the reports.

- [August 2023](reports/Monthly_Customer_Experience_Report_2023-08.html)
- [September 2023](reports/Monthly_Customer_Experience_Report_2023-09.html)

## Project structure

- `AGENTS.md` gives the standing monthly workflow and release checks.
- `.agents/skills/` contains the quantitative and qualitative Codex skills in real directories for portable discovery.
- `data/` contains the original CSVs. `config/` contains the approved theme registry and sentiment rules.
- `scripts/` contains the Python calculations and report generator. `templates/` contains the shared HTML template.
- `outputs/` contains the saved quantitative, sentiment, and theme-statistics JSON for each month. `reports/` contains the final HTML files.

## Setup and reproduction

Run the commands from this directory. The scripts use the Python 3 standard library and were verified with Python 3.9.6. No Python packages are required. Codex is used for qualitative analysis of a new month. The existing reports and their regeneration from saved results work offline without an API key.

Reproduce the included reports from saved results if needed. These commands overwrite the corresponding HTML files in the working copy.

```sh
python3 -B scripts/generate_report.py 2023-08 --first-reporting-month
python3 -B scripts/generate_report.py 2023-09
```

## Process another month

Open this directory as the project in Codex. Ask Codex to read `AGENTS.md` and use `$quantitative` and `$qualitative` for the requested month.

1. Put the original monthly CSV in `data/All_Beauty_reviews_YYYY-MM.csv`. Run the rating calculation. Use the immediately preceding month's quantitative JSON when available.
2. Use the qualitative skill to interpret both review titles and bodies. Keep the first record of each exact duplicate, retain the original record IDs, and store one sentiment per approved review–theme pair with exact source-tagged evidence. Save the validated results to `outputs/sentiment_YYYY-MM.json`.
3. Reuse approved themes. For a candidate that falls outside the existing definitions, present the evidence and obtain explicit user approval before changing the registry. Preserve the registry version used for each month.
4. Run theme statistics and render the shared template. Review the resulting figures and supporting evidence before release.

Set `month` and, where available, `prior_month` before using these commands. Omit `--previous` and its value if the preceding month's output is unavailable.

```sh
python3 -B scripts/quantitative.py "data/All_Beauty_reviews_${month}.csv" \
  --month "$month" --previous "outputs/quantitative_${prior_month}.json" \
  --output "outputs/quantitative_${month}.json"

python3 -B scripts/theme_statistics.py "outputs/sentiment_${month}.json" \
  --themes config/approved_themes.json --output "outputs/theme_statistics_${month}.json"

python3 -B scripts/generate_report.py "$month"
```

Python calculates rating metrics and theme distributions from the source data and validated classifications. The LLM interprets the written reviews. The reports retain the denominators, methodology, and evidence needed to review the results.
