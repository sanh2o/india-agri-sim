"""Automated verification suite for IndiaAgriSim v0.2."""

from __future__ import annotations

import json
import subprocess
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
DERIVED = ROOT / "data" / "derived"
WEB = ROOT / "web"


def test_counts_and_physical_bounds():
    d = json.loads((DERIVED / "districts_641_agrisim.json").read_text())
    assert len(d["districts"]) == 641
    assert d["summary"]["n_icrisat_exact"] >= 200
    assert d["summary"]["total_gw_overdraft_km3_yr"] > 0
    assert d["summary"]["grace_cross_check"]["n"] >= 500
    assert d["summary"]["grace_cross_check"]["pearson_r_overdraft_vs_tws"] < -0.25

    for row in d["districts"]:
        assert row["renewable_recharge_mm"] >= 0
        assert row["gw_overdraft_mm"] >= 0
        assert 40.0 <= row["par_kharif_wm2"] <= 150.0
        for cid, cr in row["crops"].items():
            assert 0 <= cr["y_rf"] <= cr["y_ir"] + 1
            assert cr["irrig_mm"] >= 0
            assert 0 <= cr["heat_pct"] <= 35.1


def test_domain_sanity_par_heat_and_overdraft():
    d = json.loads((DERIVED / "districts_641_agrisim.json").read_text())
    dists = d["districts"]
    punjab = [x for x in dists if x["state"].lower() == "punjab"]
    kerala = [x for x in dists if x["state"].lower() == "kerala"]
    raj = [x for x in dists if x["state"].lower() == "rajasthan"]
    assam = [x for x in dists if x["state"].lower() == "assam"]

    assert np.median([x["crops"]["rice"]["irrig_mm"] for x in punjab]) > np.median([x["crops"]["rice"]["irrig_mm"] for x in kerala])
    # Clear-sky Rajasthan has higher Kharif PAR than cloudy Assam
    assert np.median([x["par_kharif_wm2"] for x in raj]) > np.median([x["par_kharif_wm2"] for x in assam])
    # 2022 March heatwave > 30-yr mean in NW wheat belt
    hm = d["summary"]["nw_wheat_mar_heat_days"]
    assert hm["y2022"] > hm["mean_30yr"]


def test_drought_vs_wet_year_replay():
    rp = json.loads((DERIVED / "crop_replay_30yr.json").read_text())["rice"]
    ymap = dict(zip(rp["years"], rp["med_y_rainfed"]))
    assert ymap[2002] < ymap[2019]
    assert ymap[2009] < ymap[2019]
    assert ymap[2015] < ymap[2019]


def test_js_engine_heat_toggle_and_swap():
    js = """
const E = require('./web/sim_engine.js');
const d = require('./web/data/districts_agrisim.json');
const cy = require('./web/data/climate_years.json');
const wheat = d.summary.crops.find(c => c.id === 'wheat');
const pb = d.districts.find(x => x.state.toLowerCase() === 'punjab');
const r0 = E.simulateDistrictYear(pb, cy['2022'][String(pb.censuscode)], wheat, { irrigEff: 0.55, heatTol: false });
const r1 = E.simulateDistrictYear(pb, cy['2022'][String(pb.censuscode)], wheat, { irrigEff: 0.55, heatTol: true });
const sw = E.computeSwapImpact(d.districts, 0.25, 0.55, false);
console.log(JSON.stringify({ r0, r1, sw }));
"""
    out = subprocess.check_output(["node", "-e", js], cwd=ROOT, text=True)
    p = json.loads(out)
    assert p["r0"]["yRainfed"] <= p["r0"]["yIrrigPot"]
    assert p["r1"]["heatPenPct"] <= p["r0"]["heatPenPct"]
    assert p["sw"]["savedKm3Yr"] > 0


def test_no_private_paths_in_web():
    hits = [str(p) for p in WEB.rglob("*") if p.is_file() and p.suffix in (".html", ".css", ".js", ".json") and "/home/dev" in p.read_text(errors="ignore")]
    assert not hits, f"Private paths leaked: {hits}"
