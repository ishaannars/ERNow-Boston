"""Register a dated forecast of the next CMS release, before CMS publishes it.

Every forecast ERNow has scored so far was checked against data that already existed.
This file is different: it is written and committed before the next release, so the
commit date proves the forecast came first. When CMS publishes, run
research/score_dated_forecast.py to score it against the rules written in
forecasts/REGISTER.md.

    python research/dated_forecast.py

Writes forecasts/forecast_after_<basis release>.csv (every U.S. hospital with a current
OP-18b value) and prints the file's SHA-256 for REGISTER.md. Uses only the saved
national panel, so the raw CMS archives are not needed.
"""
import hashlib
import json
import sys
from datetime import date
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
import national_model as nm  # noqa: E402

OUT_DIR = ROOT / "forecasts"


def build():
    panel = nm.load_panel()
    df, snaps = nm.make_transitions(panel)
    labeled = df[df["target"].notna()]
    T = int(labeled["t"].max())
    deploy_train, calib = labeled[labeled["t"] <= T - 1], labeled[labeled["t"] == T]
    full_cols = nm.FEATURE_GROUPS["+ geography & peers (full)"]

    # Use the model the published contest selected, so this matches what the app shows.
    selected = json.loads(nm.RESULTS_PATH.read_text())["selected_model"]
    model = nm.candidate_models()[selected].fit(deploy_train)
    cqr = nm.CQR(full_cols).fit(deploy_train, calib)

    now = df[(df["t"] == df["t"].max()) & df["op18b"].notna()].copy()
    now["forecast_op18b"] = model.predict(now)
    lo, hi = cqr.predict(now)
    now["lo80"] = np.minimum(lo, now["forecast_op18b"])
    now["hi80"] = np.maximum(hi, now["forecast_op18b"])

    basis = pd.Timestamp(snaps[-1])
    out = pd.DataFrame({
        "facility_id": now["facility_id"].astype(str).str.zfill(6),
        "facility_name": now["facility_name"],
        "state": now["state"],
        "county": now["county"],
        "basis_release": basis.date().isoformat(),
        "basis_period_end": now["op18b_period_end"].dt.date.astype(str),
        "latest_op18b": now["op18b"].round(1),
        "forecast_op18b": now["forecast_op18b"].round(1),
        "lo80": now["lo80"].round(1),
        "hi80": now["hi80"].round(1),
    }).sort_values("facility_id").reset_index(drop=True)
    return out, selected, basis


REGISTER = """# Dated forecast register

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
{rows}
"""


def main():
    out, selected, basis = build()
    OUT_DIR.mkdir(exist_ok=True)
    path = OUT_DIR / f"forecast_after_{basis:%Y-%m}.csv"
    if path.exists():
        print(f"{path.name} is already registered. Registered forecasts are never overwritten.")
        return
    out.to_csv(path, index=False, lineterminator="\n")
    digest = hashlib.sha256(path.read_bytes()).hexdigest()
    width = float((out["hi80"] - out["lo80"]).median())
    import sklearn
    rows = [f"| `{path.name}` | {date.today().isoformat()} | {basis.date()} | {len(out):,} | "
            f"{selected} (scikit-learn {sklearn.__version__}) | {width:.0f} min | `{digest}` |"]
    reg = OUT_DIR / "REGISTER.md"
    if reg.exists():
        old = [line for line in reg.read_text().splitlines() if line.startswith("| `forecast_after_")]
        rows = old + rows
    reg.write_text(REGISTER.format(rows="\n".join(rows)))
    print(f"Registered {path.relative_to(ROOT)}: {len(out):,} hospitals, model {selected}")
    print(f"SHA-256 {digest}")
    print("Next: commit and push today, so the commit date is before CMS publishes.")


if __name__ == "__main__":
    main()
