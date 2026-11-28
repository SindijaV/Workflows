# Monthly Customer Experience Report

## Purpose

Produce standardized, comparable monthly customer experience reports from beauty product reviews. Use the same metric definitions, approved themes, and report layout across months.

## Monthly workflow

1. Develop and test the full workflow locally using only `data/All_Beauty_reviews_2023-08.csv`. Complete the August report and pass the quality checks before downloading, inspecting, or using September data.
2. After August is complete and tested, process September 2023 using these instructions and the same skills, code, and HTML template. Use the same workflow for later months.
3. For each run, validate the input, execute the quantitative analysis, review theme coverage and obtain any required approvals, classify sentiment, calculate theme statistics, then render and verify the report.

## Quantitative analysis

- Execute reusable Python code to calculate total review count, arithmetic mean star rating, and the percentage of rated reviews with 1 or 2 stars. Use all accepted review records for the count and valid 1–5-star ratings for rating-based denominators. Document any exclusions and their counts.
- Where the immediately prior month is available, use the same code and definitions for both months. Report current minus prior values for counts and average ratings, and percentage-point changes for the low-rating share. Mark unavailable comparisons and zero-denominator metrics as unavailable. Calculate from unrounded values and round only for display.
- Validate the input schema, reporting month, duplicate records, missing fields, and rating values. Reconcile accepted and excluded rows with the input total, and verify metric denominators, ranges, and month-to-month differences. Use executed code for all numerical results.

## Qualitative analysis and theme approval

- Use an LLM to read both the CSV `title` and `text` fields together for theme discovery and aspect-based sentiment analysis in every month. Follow `config/sentiment_analysis.json` and use the approved registry in `config/approved_themes.json`. Star ratings, generic praise, product names, and statements of intended use alone do not support a classification. Allow multiple themes per review. For each review and mentioned theme, assign one label: positive, negative, neutral, or mixed. Use mixed when the text expresses both positive and negative sentiment about that theme.
- Keep the first occurrence of exact duplicate records, consistent with the quantitative analysis. Record a stable review ID or source-record reference, a brief rationale, and verbatim supporting passages tagged with their source field (`title` or `text`). Verify each quotation against that original field. Preserve original-language evidence. Combine relevant evidence across fields into one classification per review and theme, and count repeated statements once. Use neutral for a concrete aspect observation without a clear evaluation. For mixed sentiment, capture evidence for both opinions, including when they occur in different fields. Flag unresolved aspects for manual inspection and retain any independently supported classifications.
- Present the initial proposed theme list with definitions and representative evidence. Wait for the user's explicit approval before finalizing the list or producing final theme results.
- In later months, identify candidate themes and check whether approved definitions already cover them. For uncovered candidates, present the proposed addition, evidence, and reason it is distinct. Keep proposals out of the approved list and final theme statistics until explicitly approved. Require explicit approval for any addition, removal, rename, or scope change, and record the approved version used for each report.

## Theme statistics

- Use Python to calculate distinct review counts per approved theme and each theme's share of accepted reviews. For sentiment breakdowns, count and calculate each label's share of the reviews mentioning that theme. Count each review once per theme. Label denominators and indicate that theme shares can sum to more than 100% because reviews can mention several themes.
- Check that sentiment counts sum to each theme's review count and that all counts and percentages reconcile to the classifications. Mark zero-denominator percentages as unavailable.

## Reusable skills and project layout

- Maintain and use `.agents/skills/quantitative/SKILL.md` for monthly calculations, comparisons, procedures, supporting Python code, and validation checks.
- Maintain and use `.agents/skills/qualitative/SKILL.md` for theme discovery, sentiment classification, evidence capture, theme approval, and consistency checks.
- Preserve original CSV files in `data/`. Keep reusable code in `scripts/`, the shared HTML template in `templates/`, and generated reports in `reports/`. Identify reports by reporting month.

## HTML reporting and release checks

- From the project root, run `python3 -B scripts/generate_report.py YYYY-MM` after validating the three monthly JSON outputs and the matching approved registry. Use `--first-reporting-month` only for the first report. The generator uses `templates/monthly_customer_experience.html` and saves `reports/Monthly_Customer_Experience_Report_YYYY-MM.html`. Include the reporting month, quantitative metrics, prior-month comparisons where available, theme counts and percentages, sentiment findings, and traceable supporting review passages.
- Before finalizing, verify input handling, executed calculations, classification consistency, evidence traceability, theme approvals, and report completeness. Resolve discrepancies and use only verified review passages and code-generated numerical results.
