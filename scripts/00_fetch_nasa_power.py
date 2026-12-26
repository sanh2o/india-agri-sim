#!/usr/bin/env python3
"""Fetch NASA POWER regional climatology (ALLSKY_SFC_PAR_TOT, T2M_MAX, T2M_MIN) across India (9 tiles)."""

from __future__ import annotations

import json
import sys
import time
import urllib.request
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd
from scipy.spatial import cKDTree

ROOT = Path(__file__).resolve().parents[1]
RAW_DIR = ROOT / "data" / "raw"
OUT_JSON = RAW_DIR / "nasa_power_india.json"
DIST_PARQUET = Path("IndiaLithoSoil/main/data/derived/districts_641_lithosoil.parquet")

UA = "IndiaAgriSim/0.2"
PARAMS = ["ALLSKY_SFC_PAR_TOT", "T2M_MAX", "T2M_MIN"]
LAT_BANDS = [(6, 16), (16, 26), (26, 36)]
LON_BANDS = [(68, 78), (78, 88), (88, 98)]
MONTHS = ["JAN", "FEB", "MAR", "APR", "MAY", "JUN", "JUL", "AUG", "SEP", "OCT", "NOV", "DEC"]


def fetch_tile(param: str, lat0: int, lat1: int, lon0: int, lon1: int) -> list[dict[str, Any]]:
    url = (
        f"https://power.larc.nasa.gov/api/temporal/climatology/regional?"
        f"parameters={param}&community=AG&latitude-min={lat0}&latitude-max={lat1}"
        f"&longitude-min={lon0}&longitude-max={lon1}&format=JSON"
    )
    req = urllib.request.Request(url, headers={"User-Agent": UA})
    with urllib.request.urlopen(req, timeout=25) as r:
        data = json.loads(r.read().decode("utf-8"))
    out = []
    for feat in data.get("features", []):
        coords = feat["geometry"]["coordinates"]
        lon, lat = float(coords[0]), float(coords[1])
        vals = feat["properties"]["parameter"].get(param, {})
        monthly = [vals.get(m) for m in MONTHS]
        if any(v is None or v < -900 for v in monthly):
            continue
        out.append({"lat": lat, "lon": lon, "m": [round(float(v), 3) for v in monthly]})
    return out


def interpolate_param(pts: list[dict[str, Any]], d_lats: np.ndarray, d_lons: np.ndarray) -> np.ndarray:
    coords = np.array([[p["lat"], p["lon"]] for p in pts], dtype=np.float64)
    vals = np.array([p["m"] for p in pts], dtype=np.float64)
    tree = cKDTree(coords)
    dists, idxs = tree.query(np.column_stack([d_lats, d_lons]), k=min(4, len(pts)))
    if dists.ndim == 1:
        dists = dists[:, None]
        idxs = idxs[:, None]
    w = 1.0 / np.maximum(dists, 0.05) ** 2
    w /= w.sum(axis=1, keepdims=True)
    return np.einsum("ij,ijk->ik", w, vals[idxs])


def main() -> int:
    RAW_DIR.mkdir(parents=True, exist_ok=True)
    if OUT_JSON.exists() and OUT_JSON.stat().st_size > 20000:
        d = json.loads(OUT_JSON.read_text())
        print(f"Cached {OUT_JSON.name} ({len(d.get('districts', {}))} districts)")
        return 0

    grid_data: dict[str, list[dict[str, Any]]] = {}
    for param in PARAMS:
        pts_map: dict[tuple[float, float], dict[str, Any]] = {}
        print(f"Fetching {param} (9 tiles)...", flush=True)
        for la0, la1 in LAT_BANDS:
            for lo0, lo1 in LON_BANDS:
                for attempt in range(2):
                    try:
                        hits = fetch_tile(param, la0, la1, lo0, lo1)
                        for h in hits:
                            pts_map[(round(h["lat"], 2), round(h["lon"], 2))] = h
                        break
                    except Exception as exc:
                        print(f"  [retry {attempt+1}] {param} [{la0}:{la1},{lo0}:{lo1}]: {exc}", flush=True)
                        time.sleep(1.5)
                time.sleep(0.25)
        grid_data[param] = list(pts_map.values())
        print(f"  -> {len(grid_data[param])} unique grid points", flush=True)
        if len(grid_data[param]) < 50:
            raise RuntimeError(f"Too few NASA POWER points for {param}: {len(grid_data[param])}")

    df = pd.read_parquet(DIST_PARQUET)
    d_lats = df["lat"].to_numpy(dtype=np.float64)
    d_lons = df["lon"].to_numpy(dtype=np.float64)
    ccs = df["censuscode"].astype(int).tolist()

    par_m = interpolate_param(grid_data["ALLSKY_SFC_PAR_TOT"], d_lats, d_lons)  # (641, 12)
    tx_m = interpolate_param(grid_data["T2M_MAX"], d_lats, d_lons)
    tn_m = interpolate_param(grid_data["T2M_MIN"], d_lats, d_lons)

    # Check units (W/m2 vs MJ/m2/day) — NASA POWER AG climatology PAR is typically W/m2 (~60-140) or MJ/m2/day (~6-13)
    par_med_raw = float(np.median(par_m))
    # Convert MJ/m2/day -> W/m2 if needed (1 MJ/m2/day = 11.574 W/m2)
    par_scale = 11.574 if par_med_raw < 25.0 else 1.0
    par_wm2 = par_m * par_scale

    # Seasonal means: Kharif Jun-Oct (5..9), Rabi Nov-Mar (10,11,0,1,2)
    par_kh = par_wm2[:, [5, 6, 7, 8, 9]].mean(axis=1)
    par_rb = par_wm2[:, [10, 11, 0, 1, 2]].mean(axis=1)
    par_an = par_wm2.mean(axis=1)

    med_kh = float(np.median(par_kh))
    med_rb = float(np.median(par_rb))
    med_an = float(np.median(par_an))

    # Gentle radiation scaling factor around 1.0 (radiation ceiling responds sub-linearly with canopy saturation)
    pf_kh = np.clip(0.5 + 0.5 * (par_kh / med_kh), 0.72, 1.22)
    pf_rb = np.clip(0.5 + 0.5 * (par_rb / med_rb), 0.75, 1.20)
    pf_an = np.clip(0.5 + 0.5 * (par_an / med_an), 0.78, 1.18)

    out_dists = {}
    for i, cc in enumerate(ccs):
        out_dists[str(cc)] = {
            "par_kharif_wm2": round(float(par_kh[i]), 1),
            "par_rabi_wm2": round(float(par_rb[i]), 1),
            "par_annual_wm2": round(float(par_an[i]), 1),
            "par_factor_kharif": round(float(pf_kh[i]), 3),
            "par_factor_rabi": round(float(pf_rb[i]), 3),
            "par_factor_annual": round(float(pf_an[i]), 3),
            "tmax_mar_c": round(float(tx_m[i, 2]), 2),
            "tmin_jjas_c": round(float(tn_m[i, 5:9].mean()), 2),
        }

    # Physical sanity print: Konkan/NE vs Rajasthan/Punjab
    for name in ("Ratnagiri", "Jaisalmer", "Ludhiana", "East Khasi Hills", "Latur"):
        hit = df[df["district"].str.contains(name, case=False, na=False)]
        if len(hit):
            r = hit.iloc[0]
            v = out_dists[str(int(r["censuscode"]))]
            print(f"  {r['district']:20s}: PAR_kh={v['par_kharif_wm2']:5.1f} W/m2  PAR_rb={v['par_rabi_wm2']:5.1f}  Tmax_Mar={v['tmax_mar_c']:5.1f}C  Tmin_JJAS={v['tmin_jjas_c']:5.1f}C")

    payload = {
        "generated_utc": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "source": "NASA POWER Climatology API (community=AG)",
        "par_raw_median": round(par_med_raw, 3),
        "par_scale_to_wm2": par_scale,
        "national_medians_wm2": {"kharif": round(med_kh, 1), "rabi": round(med_rb, 1), "annual": round(med_an, 1)},
        "grid_counts": {k: len(v) for k, v in grid_data.items()},
        "districts": out_dists,
    }
    OUT_JSON.write_text(json.dumps(payload, indent=2))
    print(f"Saved {OUT_JSON.name} ({OUT_JSON.stat().st_size/1024:.1f} KB)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
