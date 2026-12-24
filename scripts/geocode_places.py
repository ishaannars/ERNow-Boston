"""Replace approximate coordinates with U.S. Census geocoder results.

    python scripts/geocode_places.py

Geocodes every row that has a street address in data/boston_places.csv,
data/border_er_data.csv, and data/nearby_ed_candidates.csv (the same Census service used for
the Boston ER addresses). Neighborhoods have no single address, so they keep their
approximate centers. Rows the geocoder can't match are left unchanged and listed.
"""
from datetime import date
from pathlib import Path

import pandas as pd
import requests

ROOT = Path(__file__).resolve().parents[1]
URL = "https://geocoding.geo.census.gov/geocoder/locations/onelineaddress"
FILES = ["boston_places.csv", "border_er_data.csv", "nearby_ed_candidates.csv"]


def geocode(address):
    r = requests.get(URL, params={"address": address, "benchmark": "Public_AR_Current", "format": "json"}, timeout=30)
    matches = r.json()["result"]["addressMatches"]
    if not matches:
        return None
    c = matches[0]["coordinates"]
    return round(float(c["y"]), 6), round(float(c["x"]), 6)


def main():
    stamp = f"Census Public_AR_Current, checked {date.today().isoformat()}"
    for name in FILES:
        path = ROOT / "data" / name
        df = pd.read_csv(path, dtype=str)
        changed, missed = 0, []
        for i, row in df.iterrows():
            address = str(row.get("address") or "").strip()
            if not address or address == "nan":
                continue
            try:
                hit = geocode(address)
            except Exception:
                hit = None
            if hit is None:
                missed.append(row.iloc[0])
                continue
            df.loc[i, ["latitude", "longitude"]] = [str(hit[0]), str(hit[1])]
            df.loc[i, "coordinate_source"] = stamp
            changed += 1
        df.to_csv(path, index=False)
        print(f"{name}: {changed} geocoded" + (f"; not matched, kept approximate: {', '.join(missed)}" if missed else ""))


if __name__ == "__main__":
    main()
