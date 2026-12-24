"""Forecasts for ERs just outside Boston, built the same way as data/boston_forecast.csv.

These ERs are in data/border_er_data.csv because research/coverage_check.py found they can be
the quickest choice from places ERNow offers. Kept separate from the Boston file so every
Boston research result stays exactly as published.

    python scripts/build_border_forecast.py
"""
import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd
from sklearn.neighbors import NearestNeighbors

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
import national_model as nm  # noqa: E402

BORDER_CSV = ROOT / "data" / "border_er_data.csv"
OUT = ROOT / "data" / "border_forecast.csv"


def main():
    panel = nm.load_panel()
    df, _ = nm.make_transitions(panel)
    labeled = df[df["target"].notna()]
    T = int(labeled["t"].max())
    deploy_train, calib = labeled[labeled["t"] <= T - 1], labeled[labeled["t"] == T]
    full_cols = nm.FEATURE_GROUPS["+ geography & peers (full)"]
    selected = json.loads(nm.RESULTS_PATH.read_text())["selected_model"]
    model = nm.candidate_models()[selected].fit(deploy_train)
    cqr = nm.CQR(full_cols).fit(deploy_train, calib)

    now = df[df["t"] == df["t"].max()].copy()
    now["forecast"] = model.predict(now)
    now["lo80"], now["hi80"] = cqr.predict(now)
    now["lo80"] = np.minimum(now["lo80"], now["forecast"])
    now["hi80"] = np.maximum(now["hi80"], now["forecast"])

    # Peers: same structural features and weights as national_model.run().
    acu = nm.load_acuity()
    now = now.merge(acu, on="facility_id", how="left") if len(acu) else now
    for c in ["serious_volume", "cardiac_surgery", "inpatient_volume"]:
        now[c] = now[c].fillna(0.0) if c in now else 0.0
    feat = now[["edv", "rating", "serious_volume", "cardiac_surgery", "inpatient_volume"]].copy()
    feat["edv"] = feat["edv"].fillna(feat["edv"].median())
    feat["rating"] = feat["rating"].fillna(feat["rating"].median())
    feat[["serious_volume", "inpatient_volume", "cardiac_surgery"]] *= 1.5
    feat = pd.concat([feat, pd.get_dummies(now[["hospital_type", "ownership"]].fillna("Unknown"), dtype=float) * 2.0], axis=1)
    featn = (feat - feat.mean()) / feat.std().replace(0, 1)
    nn = NearestNeighbors(n_neighbors=26).fit(featn.to_numpy())

    changes = df["delta"].dropna()
    mad = float(np.median(np.abs(changes - changes.median()))) * 1.4826 or 1.0

    border = pd.read_csv(BORDER_CSV, dtype={"cms_provider_id": str})
    rows = []
    for _, b in border.iterrows():
        hit = now[now["facility_id"].astype(str).str.zfill(6) == str(b["cms_provider_id"]).zfill(6)]
        if hit.empty:
            continue
        h = hit.iloc[0]
        idx = now.index.get_loc(hit.index[0])
        _, nbr = nn.kneighbors(featn.iloc[[idx]].to_numpy())
        peer_med = float(now.iloc[[i for i in nbr[0] if i != idx][:25]]["op18b"].median())
        rows.append({
            "hospital": b["hospital"], "cms_provider_id": str(b["cms_provider_id"]).zfill(6), "ed_type": b["ed_type"],
            "latest_op18b": float(h["op18b"]), "period_end": str(h["op18b_period_end"].date()),
            "forecast_op18b": float(h["forecast"]), "lo80": float(h["lo80"]), "hi80": float(h["hi80"]),
            "peer_median_op18b": peer_med, "vs_peers_min": float(h["op18b"] - peer_med),
            "left_without_seen_pct": float(h["op22"]) if pd.notna(h["op22"]) else None,
            "national_median_left_without_seen_pct": float(now["op22"].median()),
            "latest_change_min": float(h["delta"]) if pd.notna(h["delta"]) else None,
            "change_flag": bool(pd.notna(h["delta"]) and abs(h["delta"]) > 2.5 * mad),
        })
    pd.DataFrame(rows).to_csv(OUT, index=False)
    print(f"Wrote {OUT.relative_to(ROOT)}: {len(rows)} ERs" + ("" if len(acu) else
          " (no CMS archives found, so peers skip the case-mix features; run where the archives are saved)"))


if __name__ == "__main__":
    main()
