"""A registered forecast must never change after it is committed."""
import hashlib
import re
from pathlib import Path

import pandas as pd

FORECASTS = Path(__file__).resolve().parents[1] / "forecasts"


def _registered():
    text = (FORECASTS / "REGISTER.md").read_text()
    return dict(re.findall(r"\| `(forecast_after_[\d-]+\.csv)` \|.*\| `([0-9a-f]{64})` \|", text))


def test_every_forecast_file_is_registered():
    files = {p.name for p in FORECASTS.glob("forecast_after_*.csv")}
    assert files and files == set(_registered())


def test_forecasts_unchanged_since_registration():
    for name, digest in _registered().items():
        assert hashlib.sha256((FORECASTS / name).read_bytes()).hexdigest() == digest, name


def test_ranges_contain_the_forecast():
    for name in _registered():
        f = pd.read_csv(FORECASTS / name)
        assert (f["lo80"] <= f["forecast_op18b"]).all() and (f["forecast_op18b"] <= f["hi80"]).all()
