"""Does ERNow include every ER that could be the quickest from the places it offers?

For each starting place in data/boston_places.csv, every nearby ER in
data/nearby_ed_candidates.csv gets a chance of being quickest (same simulation as the app,
drive estimated as in boston_choice_analysis.py). Rule, set before running: any ER with a
5% or higher chance from an offered place must be in ERNow. tests/test_coverage.py enforces it.

    python research/coverage_check.py
"""
import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from ernow_core import chance_fastest  # noqa: E402

PLAUSIBLE = 0.05


def drive_minutes(lat, lon, lats, lons):
    """Straight-line miles x1.35 road factor at 18 mph, plus 3 minutes to park."""
    dy = (np.asarray(lats) - lat) * 69.0
    dx = (np.asarray(lons) - lon) * 69.0 * np.cos(np.radians(lat))
    return np.hypot(dx, dy) * 1.35 / 18 * 60 + 3


def load_ers():
    keep = ["hospital", "latitude", "longitude", "cms_provider_id"]
    boston = pd.read_csv(ROOT / "data/boston_er_data.csv", dtype={"cms_provider_id": str})
    border = pd.read_csv(ROOT / "data/border_er_data.csv", dtype={"cms_provider_id": str})
    included = pd.concat([boston, border])
    included = included[(included["ed_type"] == "general") & (included["status"] == "open")][keep]
    cand = pd.read_csv(ROOT / "data/nearby_ed_candidates.csv", dtype={"cms_provider_id": str})[keep]
    cand = cand[~cand["hospital"].isin(included["hospital"])]
    ers = pd.concat([included.assign(included=True), cand.assign(included=False)], ignore_index=True)
    fc = sorted((ROOT / "forecasts").glob("forecast_after_*.csv"))[-1]
    f = pd.read_csv(fc, dtype={"facility_id": str}).set_index("facility_id")
    ids = ers["cms_provider_id"].str.zfill(6)
    ers["mid"], ers["lo"], ers["hi"] = ids.map(f["forecast_op18b"]), ids.map(f["lo80"]), ids.map(f["hi80"])
    return ers


def check():
    ers = load_ers()
    places = pd.read_csv(ROOT / "data/boston_places.csv")
    rows = []
    for _, p in places.iterrows():
        d = drive_minutes(p["latitude"], p["longitude"], ers["latitude"], ers["longitude"])
        ch = chance_fastest(d, ers["mid"], ers["lo"], ers["hi"])
        top = ers.assign(chance=ch).sort_values("chance", ascending=False)
        missing = top[(~top["included"]) & (top["chance"] >= PLAUSIBLE)]
        rows.append({"place": p["name"], "quickest": top.iloc[0]["hospital"],
                     "quickest_included": bool(top.iloc[0]["included"]),
                     "missing": {r.hospital: round(float(r.chance), 3) for r in missing.itertuples()}})
    return rows


if __name__ == "__main__":
    rows = check()
    bad = [r for r in rows if r["missing"]]
    (ROOT / "data/coverage_results.json").write_text(json.dumps(
        {"rule": f"Every ER with a {PLAUSIBLE:.0%}+ chance of being quickest from an offered place is included",
         "places": len(rows), "places_failing": len(bad), "rows": rows}, indent=2))
    print(f"{len(rows)} places checked, {len(bad)} missing a plausible ER")
    for r in bad:
        print(" ", r["place"], r["missing"])
