"""Score the registered forecast once CMS publishes the next release.

Rules are fixed in forecasts/REGISTER.md before the data exists. Only hospitals whose
OP-18b reporting period is newer than the forecast's basis period are scored, so an
unchanged number carried over by CMS cannot count as a correct forecast.

    python national_model.py              # after saving the new CMS archive
    python research/score_dated_forecast.py
"""
import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
import national_model as nm  # noqa: E402

FORECASTS = ROOT / "forecasts"
# Pre-registered thresholds (also written in forecasts/REGISTER.md).
MAE_BAR = 12.9            # Persistence average error across the 6 walk-forward years, in minutes
COVERAGE_BAND = (0.75, 0.85)
FASTEST_PICK_BAR = 0.70   # share of counties (3+ hospitals) where the forecast picked the quickest ER


def boston_general_ids():
    b = pd.read_csv(nm.BOSTON_CSV, dtype={"cms_provider_id": str})
    b = b[b["ed_type"].fillna("general") == "general"]
    return set(b["cms_provider_id"].dropna().str.zfill(6))


def score(forecast_path):
    fc = pd.read_csv(forecast_path, dtype={"facility_id": str})
    basis_release = pd.Timestamp(fc["basis_release"].iloc[0])
    basis_period = pd.Timestamp(fc["basis_period_end"].max())

    panel = nm.load_panel()
    panel["facility_id"] = panel["facility_id"].astype(str).str.zfill(6)
    later = panel[panel["snapshot"] > basis_release]
    if later.empty:
        return None
    release = later["snapshot"].min()
    new = later[(later["snapshot"] == release) & (later["op18b_period_end"] > basis_period)]
    m = fc.merge(new[["facility_id", "op18b"]].rename(columns={"op18b": "actual"}), on="facility_id")
    m = m.dropna(subset=["actual"])
    if m.empty:
        return {"release": str(release.date()), "scored": 0, "note": "No hospital has a newer reporting period yet."}

    err = (m["actual"] - m["forecast_op18b"]).abs()
    covered = (m["actual"] >= m["lo80"]) & (m["actual"] <= m["hi80"])
    picks, chance = [], []
    for _, g in m.groupby(["state", "county"]):
        if len(g) >= 3:
            picks.append(float(g["forecast_op18b"].idxmin() == g["actual"].idxmin()))
            chance.append(1 / len(g))

    bos = m[m["facility_id"].isin(boston_general_ids())]
    boston = None
    if len(bos) >= 2:
        boston = {"hospitals": int(len(bos)),
                  "mae_min": round(float((bos["actual"] - bos["forecast_op18b"]).abs().mean()), 1),
                  "forecast_fastest": bos.loc[bos["forecast_op18b"].idxmin(), "facility_name"],
                  "actual_fastest": bos.loc[bos["actual"].idxmin(), "facility_name"]}
        boston["fastest_held"] = boston["forecast_fastest"] == boston["actual_fastest"]

    mae, cov = float(err.mean()), float(covered.mean())
    pick = float(np.mean(picks)) if picks else None
    return {
        "forecast_file": forecast_path.name,
        "release": str(release.date()),
        "scored": int(len(m)),
        "mae_min": round(mae, 1),
        "coverage_80": round(cov, 3),
        "fastest_pick": None if pick is None else round(pick, 3),
        "fastest_pick_chance": round(float(np.mean(chance)), 3) if chance else None,
        "counties": len(picks),
        "boston": boston,
        "passed": {
            "accuracy": mae <= MAE_BAR,
            "ranges": COVERAGE_BAND[0] <= cov <= COVERAGE_BAND[1],
            "local_pick": pick is not None and pick >= FASTEST_PICK_BAR,
        },
    }


def main():
    files = sorted(FORECASTS.glob("forecast_after_*.csv"))
    if not files:
        print("No registered forecast found. Run research/dated_forecast.py first.")
        return
    for f in files:
        result = score(f)
        if result is None:
            print(f"{f.name}: not scored yet. CMS has not published a newer release.")
            continue
        out = FORECASTS / f"score_{f.stem.removeprefix('forecast_after_')}.json"
        out.write_text(json.dumps(result, indent=2, default=bool))
        print(json.dumps(result, indent=2, default=bool))


if __name__ == "__main__":
    main()
