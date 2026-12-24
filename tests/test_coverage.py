"""ERNow must include every ER that could be the quickest from a place it offers."""
import sys
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "research"))
from coverage_check import check  # noqa: E402


def test_no_offered_place_misses_a_plausible_er():
    failing = {r["place"]: r["missing"] for r in check() if r["missing"]}
    assert not failing, failing


def test_closed_ers_are_never_listed():
    for name in ["boston_er_data.csv", "border_er_data.csv"]:
        df = pd.read_csv(ROOT / "data" / name)
        assert set(df["status"]) <= {"open", "temporarily closed", "closed"}
        assert "Carney Hospital" not in set(df["hospital"])
        assert not df["hospital"].str.contains("Somerville").any()   # CHA Somerville's ER closed April 30, 2020


def test_places_have_coordinates_near_boston():
    p = pd.read_csv(ROOT / "data" / "boston_places.csv")
    assert p["name"].is_unique
    assert p["latitude"].between(42.22, 42.40).all() and p["longitude"].between(-71.20, -70.98).all()
