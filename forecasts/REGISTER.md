# Dated forecast register

Each forecast here was committed before CMS published the data it predicts. The commit date
is the proof. A test checks every file against its SHA-256 below, so a forecast cannot be
edited after the fact without the build failing.

## Scoring rules (written before the data exists)

Scored with `python research/score_dated_forecast.py` once CMS publishes. Only hospitals with
a newer OP-18b reporting period count.

| Check | Passes if | Why this bar |
|---|---|---|
| Accuracy | Average error is 12.9 min or less | Persistence's average error across the 6 walk-forward test years |
| Ranges | 75% to 85% of hospitals land inside their 80% range | Within 5 points of the 80% target |
| Local pick | Forecast picks the quickest ER in at least 70% of counties with 3+ hospitals | Lowest yearly result across the 7 held-out years was 71% |
| Boston | Reported either way: did the forecast's fastest general ER stay fastest? | One city, so no pass bar |

Results are added below whether they pass or fail.

## Forecasts

| File | Registered | Basis release | Hospitals | Model | Median range width | SHA-256 |
|---|---|---|---|---|---|---|
| `forecast_after_2026-08.csv` | 2026-12-24 | 2026-08-01 | 4,081 | Persistence baseline (scikit-learn 1.6.1) | 22 min | `9712b14e00c4630ce817cacd5f96e0072e82e9fedce6f48517a5d55e485007e0` |
