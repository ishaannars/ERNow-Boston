"""Render every ERNow screen offline and check the parts people rely on.

    python scripts/smoke_test.py      # prints "All screens OK" or the first failure

Routes are faked (a fixed drive per ER), and every other outside service is offline, so the
check is fast and never depends on the network.
"""
import sys
from pathlib import Path

import pandas as pd
from streamlit.testing.v1 import AppTest

ROOT = Path(__file__).resolve().parents[1]
FIXTURE = '''
import sys, runpy
sys.path.insert(0, ROOT)
from unittest.mock import patch
import requests
import streamlit as st

class Route:
    def raise_for_status(self): pass
    def json(self): return {"routes": [{"duration": 600, "distance": 4000}]}

def offline_get(url, **kwargs):
    if "project-osrm.org" in url:
        return Route()
    raise requests.RequestException("offline")

if "ready" not in st.session_state:
    st.session_state["ready"] = True
    if ORIGIN:
        st.session_state["origin"] = ORIGIN
    st.session_state["ernow_view"] = VIEW
with patch("requests.get", side_effect=offline_get):
    runpy.run_path(ROOT + "/app.py", run_name="__main__")
'''


def run(view="ERNow", origin=(42.34, -71.089, "Northeastern University")):
    code = (FIXTURE.replace("ROOT", repr(str(ROOT)), 2).replace("ORIGIN", repr(origin))
            .replace("VIEW", repr(view)))
    at = AppTest.from_string(code, default_timeout=180).run()
    assert not at.exception, f"{view}: {[e.message for e in at.exception]}"
    return at, " ".join(m.value for m in at.markdown)


def main():
    checks = []
    at, page = run(origin=None)
    assert "tel:911" in page and "tel:988" in page, "safety banner must show 911 and 988"
    assert any(s.label == "Or search a campus or neighborhood" for s in at.selectbox), "place search missing"
    at.selectbox(key="place_pick").select("Northeastern University").run()
    assert not at.exception and at.session_state["origin"][2] == "Northeastern University", "one-tap place pick failed"
    assert 'role="listitem"' in " ".join(m.value for m in at.markdown), "picking a place should show ERs"
    checks.append("location screen and one-tap place search")

    at, page = run()
    open_general = pd.concat([pd.read_csv(ROOT / "data" / f) for f in ("boston_er_data.csv", "border_er_data.csv")])
    open_general = open_general[(open_general["ed_type"] == "general") & (open_general["status"] == "open")]
    assert 'class="answer-one" role="region"' in page, "answer card missing"
    assert page.count('role="listitem"') == len(open_general), "every open general ER needs a card"
    assert "Carney Hospital</span>" not in page
    assert "Open driving directions to" in page
    checks.append(f"answer card and {len(open_general)} ER cards")

    for view in ("Methodology", "Forecast Model"):
        run(view=view)
        checks.append(view)
    print("All screens OK: " + ", ".join(checks))


if __name__ == "__main__":
    try:
        main()
    except AssertionError as exc:
        print("FAILED:", exc)
        sys.exit(1)
