#!/usr/bin/env python3
"""Build IndiaAgriSim v0.2 datasets: NASA POWER PAR + IMD daily Tmax/Tmin heat + 641x8x30yr + year replay bundle."""

from __future__ import annotations

import json
import re
import struct
import sys
import zipfile
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd
from scipy.spatial import cKDTree

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from agrisim.crops import AQUIFER_RECHARGE_FRAC, CROPS
from agrisim.engine import simulate_crop_year
from agrisim.icrisat_parents import parent_table

ROOT = Path(__file__).resolve().parents[1]
RAW = ROOT / "data" / "raw"
DERIVED = ROOT / "data" / "derived"
WEB_DATA = ROOT / "web" / "data"

LITHOSOIL_DIST = Path("IndiaLithoSoil/main/data/derived/districts_641_lithosoil.parquet")
DAILY_RAIN_NPZ = Path("TeraIndia/main/themes/monsoon-water/results/district_daily_rain_1996_2025.npz")
ICRISAT_ZIP = Path("TeraIndia/main/themes/agri-ceiling/raw_data/icrisat_dld.csv.zip")
SOI_JSON = Path("IndiaGeoHarness/main/data/infra_timeline/india_soi_boundary.json")
DIST_META = Path("TeraIndia/main/themes/monsoon-water/results/districts_meta.json")
NASA_POWER_JSON = RAW / "nasa_power_india.json"
IWS_DATA_JS = Path("IndiaWaterSim/main/india_water_data.js")
IWS_RAIN_DIR = Path("IndiaWaterSim/main/rain")

BENCHMARK_YEARS = [2002, 2009, 2015, 2018, 2019, 2022]

STATE_ALIASES = {
    "orissa": "odisha",
    "uttaranchal": "uttarakhand",
    "pondicherry": "puducherry",
    "andaman & nicobar island": "andaman & nicobar islands",
    "nct of delhi": "delhi",
    "jammu & kashmir": "jammu and kashmir",
}


def norm_name(s: str) -> str:
    x = re.sub(r"[^a-z0-9 ]+", " ", str(s or "").lower()).strip()
    x = re.sub(r"\s+", " ", x)
    return STATE_ALIASES.get(x, x)


def load_icrisat_latest() -> dict[tuple[str, str], dict[str, Any]]:
    """2013-2017 median yield and area per ICRISAT district (311, on 1960s boundaries)."""
    with zipfile.ZipFile(ICRISAT_ZIP) as zf:
        df = pd.read_csv(zf.open(zf.namelist()[0]))
    df = df[(df["Year"] >= 2013) & (df["Year"] <= 2017)].copy()
    df["s_norm"] = df["State Name"].map(norm_name)
    df["d_norm"] = df["Dist Name"].map(norm_name)

    dist_map: dict[tuple[str, str], dict[str, Any]] = {}
    for (sn, dn), grp in df.groupby(["s_norm", "d_norm"]):
        rec: dict[str, Any] = {}
        for c in CROPS:
            ys = pd.to_numeric(grp[c.icrisat_yield_col], errors="coerce")
            ar = pd.to_numeric(grp[c.icrisat_area_col], errors="coerce")
            ok = (ys > 0) & (ar > 0)
            rec[c.id] = {
                "yield_kg_ha": round(float(ys[ok].median()), 1) if ok.any() else None,
                "area_1000ha": float(ar[ok].median()) if ok.any() else 0.0,
            }
        dist_map[(sn, dn)] = rec
    return dist_map


def icrisat_names() -> list[tuple[str, str]]:
    with zipfile.ZipFile(ICRISAT_ZIP) as zf:
        df = pd.read_csv(zf.open(zf.namelist()[0]), usecols=["State Name", "Dist Name"])
    return list(df.drop_duplicates().itertuples(index=False, name=None))


def share_matrix(ls_df: pd.DataFrame, keys: list[tuple[str, str]], land: np.ndarray) -> np.ndarray:
    """(641, 311) share of each ICRISAT district's crop area given to each Census 2011 district.

    Shares follow land area, and every column sums to 1, so national crop area is preserved.
    A district formed from two parents offers half its land to each.
    """
    pos = {k: j for j, k in enumerate(keys)}
    table = {
        (norm_name(s), norm_name(d)): [(norm_name(ps), norm_name(pd_)) for ps, pd_ in plist]
        for (s, d), plist in parent_table().items()
    }
    used = set()
    w = np.zeros((len(ls_df), len(keys)), dtype=np.float64)
    for i, (_, row) in enumerate(ls_df.iterrows()):
        k = (norm_name(row["state"]), norm_name(row["district"]))
        plist = table.get(k) or ([k] if k in pos else [])
        if k in table:
            used.add(k)
        for p in plist:
            w[i, pos[p]] = land[i] / len(plist)
    missing = set(table) - used
    if missing:
        raise ValueError(f"districts in the parent table not found in the 641: {sorted(missing)}")
    empty = [keys[j] for j in np.where(w.sum(axis=0) == 0)[0]]
    if empty:
        raise ValueError(f"ICRISAT districts with no Census 2011 district: {empty}")
    return w / w.sum(axis=0, keepdims=True)


def load_iws_temp_year(yr: int) -> tuple[np.ndarray, np.ndarray]:
    """Return (tmax, tmin) float32 (days, 511) from read-only IndiaWaterSim binary forcing."""
    raw = (IWS_RAIN_DIR / f"{yr}.bin").read_bytes()
    magic, year, days, n = struct.unpack_from("<4H", raw, 0)
    assert magic == 0x4957 and year == yr
    off_tx = 8 + days * n * 2
    off_tn = off_tx + days * n * 2
    tx = np.frombuffer(raw, dtype="<i2", count=days * n, offset=off_tx).reshape(days, n).astype(np.float32) * 0.1
    tn = np.frombuffer(raw, dtype="<i2", count=days * n, offset=off_tn).reshape(days, n).astype(np.float32) * 0.1
    return tx, tn


def extract_district_heat_metrics(ls_df: pd.DataFrame) -> tuple[dict[int, tuple[np.ndarray, np.ndarray]], np.ndarray, np.ndarray]:
    """Map 641 districts to nearest IndiaWaterSim basin (with elevation lapse check) for 1996-2025 heat days."""
    raw_js = IWS_DATA_JS.read_text()
    iws = json.loads(raw_js.split("window.IWS_DATA=", 1)[1].rstrip(";\n "))
    b_lats = np.array(iws["net"]["lat"], dtype=np.float64)
    b_lons = np.array(iws["net"]["lon"], dtype=np.float64)
    b_elev = np.array([float(b.get("elev", b.get("elev_m", 300.0)) or 300.0) for b in iws["basins"]], dtype=np.float64)
    d_lats = ls_df["lat"].to_numpy(dtype=np.float64)
    d_lons = ls_df["lon"].to_numpy(dtype=np.float64)
    d_elev = ls_df["elev_m"].fillna(300.0).to_numpy(dtype=np.float64)

    tree = cKDTree(np.column_stack([b_lats, b_lons]))
    _, nn_idx = tree.query(np.column_stack([d_lats, d_lons]))
    # Apply gentle -6.5 C/km lapse correction where elevation mismatch exceeds 250 m (clamped +/- 8 C)
    delev_m = d_elev - b_elev[nn_idx]
    lapse_c = np.where(np.abs(delev_m) > 250.0, np.clip(-0.0065 * delev_m, -8.0, 8.0), 0.0).astype(np.float32)

    by_year: dict[int, tuple[np.ndarray, np.ndarray]] = {}
    sum_mar = np.zeros(len(ls_df), dtype=np.float64)
    sum_jjas = np.zeros(len(ls_df), dtype=np.float64)
    count_y = 0
    for yr in range(1996, 2026):
        tx_b, tn_b = load_iws_temp_year(yr)
        tx = tx_b[:, nn_idx] + lapse_c[None, :]
        tn = tn_b[:, nn_idx] + lapse_c[None, :]
        # Feb 15 - Apr 5 (DOY 46..95 => 0-index 45:95)
        mar_hd = (tx[45:95] > 34.0).sum(axis=0).astype(np.float32)
        # Kharif Jun 15 - Oct 31 (DOY 166..304 => 0-index 165:304)
        jjas_hn = (tn[165:304] > 25.0).sum(axis=0).astype(np.float32)
        by_year[yr] = (mar_hd, jjas_hn)
        sum_mar += mar_hd
        sum_jjas += jjas_hn
        count_y += 1
    return by_year, (sum_mar / count_y).astype(np.float32), (sum_jjas / count_y).astype(np.float32)


def main() -> int:
    DERIVED.mkdir(parents=True, exist_ok=True)
    WEB_DATA.mkdir(parents=True, exist_ok=True)

    print("[1/5] Loading IndiaLithoSoil 641 districts & NASA POWER PAR...", flush=True)
    ls_df = pd.read_parquet(LITHOSOIL_DIST)
    n_d = len(ls_df)
    dm = json.loads(DIST_META.read_text())["districts"]
    area_by_cc = {int(r["censuscode"]): float(r.get("area_km2", 5000.0)) for r in dm if int(r.get("censuscode", 0) or 0) > 0}
    npower = json.loads(NASA_POWER_JSON.read_text())["districts"]

    par_kh = np.array([npower[str(int(c))]["par_kharif_wm2"] for c in ls_df["censuscode"]], dtype=np.float32)
    par_rb = np.array([npower[str(int(c))]["par_rabi_wm2"] for c in ls_df["censuscode"]], dtype=np.float32)
    par_an = np.array([npower[str(int(c))]["par_annual_wm2"] for c in ls_df["censuscode"]], dtype=np.float32)
    pf_kh = np.array([npower[str(int(c))]["par_factor_kharif"] for c in ls_df["censuscode"]], dtype=np.float32)
    pf_rb = np.array([npower[str(int(c))]["par_factor_rabi"] for c in ls_df["censuscode"]], dtype=np.float32)
    pf_an = np.array([npower[str(int(c))]["par_factor_annual"] for c in ls_df["censuscode"]], dtype=np.float32)

    print("[2/5] Extracting daily IMD Tmax>34C & Tmin>25C heat metrics (1996-2025)...", flush=True)
    heat_by_year, mean_mar_hd, mean_jjas_hn = extract_district_heat_metrics(ls_df)
    nw_mask = ls_df["state"].str.lower().isin(["punjab", "haryana", "uttar pradesh"]).to_numpy()
    print(f"  NW wheat belt Mar >34C days: 30-yr mean={mean_mar_hd[nw_mask].mean():.1f} | 2022 heatwave={heat_by_year[2022][0][nw_mask].mean():.1f}", flush=True)

    print("[3/5] Loading daily rain/PET & ICRISAT DLD yields...", flush=True)
    npz = np.load(DAILY_RAIN_NPZ)
    ccs = npz["censuscodes"].astype(int)
    years = npz["years"].astype(int)
    rain_all = np.where(np.isfinite(npz["rain_mm"]), np.maximum(0.0, npz["rain_mm"]), 0.0).astype(np.float32)
    pet_raw = npz["pet_mm"].astype(np.float32)
    col_pet_med = np.nanmedian(np.where(pet_raw > 0, pet_raw, np.nan), axis=0)
    col_pet_med = np.where(np.isfinite(col_pet_med), col_pet_med, 4.2)
    pet_all = np.where(np.isfinite(pet_raw) & (pet_raw > 0), pet_raw, col_pet_med[None, :])
    npz_idx_by_cc = {int(c): i for i, c in enumerate(ccs)}
    idx_arr = np.array([npz_idx_by_cc.get(int(c), 0) for c in ls_df["censuscode"]], dtype=int)
    rain_d = rain_all[:, idx_arr]
    pet_d = pet_all[:, idx_arr]

    pawc = ls_df["pawc_mm_m"].fillna(145.0).to_numpy(dtype=np.float32)
    cfvo = ls_df["cfvo_0_5"].fillna(12.0).to_numpy(dtype=np.float32)
    clay_min = ls_df["clay_min_code"].fillna(4).to_numpy(dtype=np.uint8)
    ph = ls_df["ph_0_5"].fillna(7.0).to_numpy(dtype=np.float32)
    soc = ls_df["soc_0_5"].fillna(11.0).to_numpy(dtype=np.float32)
    aq_code = ls_df["aquifer_code"].fillna(4).to_numpy(dtype=np.int32)
    ann_rain = ls_df["rain_mm"].fillna(1000.0).to_numpy(dtype=np.float32)
    grace_arr = ls_df["grace_tws_mm_yr"].to_numpy(dtype=np.float32) if "grace_tws_mm_yr" in ls_df.columns else np.full(n_d, np.nan, dtype=np.float32)

    dist_area_ha = np.array([area_by_cc.get(int(r["censuscode"]), 5000.0) * 100.0 for _, r in ls_df.iterrows()], dtype=np.float64)
    ic_dist = load_icrisat_latest()
    ic_keys = sorted(ic_dist)
    ic_names = {(norm_name(s), norm_name(d)): d.strip() for s, d in icrisat_names()}
    share = share_matrix(ls_df, ic_keys, dist_area_ha)
    n_parents = (share > 0).sum(axis=1)
    n_children = (share > 0).sum(axis=0)
    ic_match_types = [
        "none" if n_parents[i] == 0 else ("exact" if n_parents[i] == 1 and n_children[share[i] > 0][0] == 1 else "shared")
        for i in range(n_d)
    ]
    ic_yields: dict[str, np.ndarray] = {}
    ic_areas: dict[str, np.ndarray] = {}
    ic_obs: dict[str, np.ndarray] = {}
    for c in CROPS:
        obs_y = np.array([ic_dist[k][c.id]["yield_kg_ha"] or np.nan for k in ic_keys], dtype=np.float64)
        area = np.array([ic_dist[k][c.id]["area_1000ha"] for k in ic_keys], dtype=np.float64)
        part = share * area[None, :]
        ic_obs[c.id] = obs_y
        ic_areas[c.id] = part.sum(axis=1)
        if not np.isclose(ic_areas[c.id].sum(), area.sum(), rtol=1e-9):
            raise ValueError(f"{c.id}: crop area not preserved")
        # A district keeps its parent's yield (area-weighted when it has two)
        with np.errstate(invalid="ignore", divide="ignore"):
            ic_yields[c.id] = (part * np.nan_to_num(obs_y)[None, :]).sum(axis=1) / ic_areas[c.id]

    print("[4/5] Running 30-year simulation with PAR + heat stress...", flush=True)
    uniq_years = list(range(1996, 2026))
    clim_rain = np.zeros((365, n_d), dtype=np.float32)
    clim_pet = np.zeros((365, n_d), dtype=np.float32)
    for yr in uniq_years:
        ym = np.where(years == yr)[0][:365]
        clim_rain += rain_d[ym] / len(uniq_years)
        clim_pet += pet_d[ym] / len(uniq_years)

    def _pf_for(c):
        return pf_kh if c.season == "kharif" else (pf_rb if c.season == "rabi" else pf_an)

    crop_clim = {
        c.id: simulate_crop_year(
            clim_rain, clim_pet, pawc, cfvo, clay_min, ph, soc, c,
            par_factor=_pf_for(c), mar_heat_days_34=mean_mar_hd, jjas_hot_nights_25=mean_jjas_hn,
        )
        for c in CROPS
    }

    replay_years: dict[str, dict[str, Any]] = {c.id: {"years": uniq_years, "med_y_rainfed": [], "med_irrig_mm": []} for c in CROPS}
    for yr in uniq_years:
        ym = np.where(years == yr)[0][:365]
        r_y, p_y = rain_d[ym], pet_d[ym]
        mh, jh = heat_by_year[yr]
        for c in CROPS:
            res = simulate_crop_year(
                r_y, p_y, pawc, cfvo, clay_min, ph, soc, c,
                par_factor=_pf_for(c), mar_heat_days_34=mh, jjas_hot_nights_25=jh,
            )
            replay_years[c.id]["med_y_rainfed"].append(round(float(np.median(res["y_rainfed_kg_ha"])), 1))
            replay_years[c.id]["med_irrig_mm"].append(round(float(np.median(res["gross_irrig_mm"])), 1))

    # Overdraft ledger
    rech_frac = np.array([AQUIFER_RECHARGE_FRAC.get(int(a), 0.10) for a in aq_code], dtype=np.float32)
    renewable_rech_mm = ann_rain * rech_frac
    total_gross_irrig_vol_m3 = np.zeros(n_d, dtype=np.float64)
    for c in CROPS:
        total_gross_irrig_vol_m3 += ic_areas[c.id] * 1000.0 * 10.0 * crop_clim[c.id]["gross_irrig_mm"]
    irrig_demand_mm = total_gross_irrig_vol_m3 / np.maximum(dist_area_ha * 10.0, 1.0)
    gw_overdraft_mm = np.maximum(0.0, irrig_demand_mm - renewable_rech_mm)
    borrowed_share_pct = np.clip((gw_overdraft_mm / np.maximum(irrig_demand_mm, 1.0)) * 100.0, 0.0, 100.0)

    print("[5/5] Exporting v0.2 JSON, Parquet & 6-year replay bundle...", flush=True)
    records = []
    for i, row in ls_df.iterrows():
        rec: dict[str, Any] = {
            "censuscode": int(row["censuscode"]),
            "district": row["district"],
            "state": row["state"],
            "lat": round(float(row["lat"]), 3),
            "lon": round(float(row["lon"]), 3),
            "area_km2": round(float(dist_area_ha[i] / 100.0), 1),
            "sgfu_id": int(row["sgfu_id"]),
            "sgfu_short": row["sgfu_short"],
            "lithology": row["lithology"],
            "clay_min_code": int(row["clay_min_code"]),
            "clay_mineralogy": row["clay_mineralogy"],
            "aquifer_code": int(row["aquifer_code"]),
            "aquifer_archetype": row["aquifer_archetype"],
            "pawc_mm_m": round(float(pawc[i]), 1),
            "cfvo_pct": round(float(cfvo[i]), 1),
            "ph": round(float(ph[i]), 2),
            "soc_g_kg": round(float(soc[i]), 2),
            "rain_mm": round(float(ann_rain[i]), 0),
            "par_kharif_wm2": round(float(par_kh[i]), 1),
            "par_rabi_wm2": round(float(par_rb[i]), 1),
            "par_annual_wm2": round(float(par_an[i]), 1),
            "pf_kh": round(float(pf_kh[i]), 3),
            "pf_rb": round(float(pf_rb[i]), 3),
            "pf_an": round(float(pf_an[i]), 3),
            "mar_heat_days_34": round(float(mean_mar_hd[i]), 1),
            "jjas_hot_nights_25": round(float(mean_jjas_hn[i]), 1),
            "renewable_recharge_mm": round(float(renewable_rech_mm[i]), 1),
            "irrig_demand_mm": round(float(irrig_demand_mm[i]), 1),
            "gw_overdraft_mm": round(float(gw_overdraft_mm[i]), 1),
            "borrowed_share_pct": round(float(borrowed_share_pct[i]), 1),
            "primary_constraint": row["primary_constraint"],
            "icrisat_match": ic_match_types[i],
            "icrisat_parent": " + ".join(ic_names[ic_keys[j]] for j in np.where(share[i] > 0)[0]) or None,
            "grace_tws_mm_yr": round(float(grace_arr[i]), 2) if np.isfinite(grace_arr[i]) else None,
            "crops": {},
        }
        for c in CROPS:
            cr = crop_clim[c.id]
            ya = ic_yields[c.id][i]
            rec["crops"][c.id] = {
                "y_rf": round(float(cr["y_rainfed_kg_ha"][i]), 0),
                "y_ir": round(float(cr["y_irrig_pot_kg_ha"][i]), 0),
                "y_act": round(float(ya), 0) if np.isfinite(ya) else None,
                "area_kha": round(float(ic_areas[c.id][i]), 2),
                "etc_mm": round(float(cr["etc_mm"][i]), 0),
                "irrig_mm": round(float(cr["gross_irrig_mm"][i]), 0),
                "wl_pct": round(float(cr["waterlog_penalty_pct"][i]), 1),
                "soil_pct": round(float(cr["soil_penalty_pct"][i]), 1),
                "heat_pct": round(float(cr["heat_penalty_pct"][i]), 1),
            }
        records.append(rec)

    flat_rows = [{k: v for k, v in r.items() if k != "crops"} | {"rice_y_rf": r["crops"]["rice"]["y_rf"], "wheat_y_rf": r["crops"]["wheat"]["y_rf"], "wheat_heat_pct": r["crops"]["wheat"]["heat_pct"]} for r in records]
    pd.DataFrame(flat_rows).to_parquet(DERIVED / "districts_641_agrisim.parquet", index=False)

    val = {}
    for c in CROPS:
        # Compare on ICRISAT's own districts, so a yield shared by several new districts counts once
        pot = (share * crop_clim[c.id]["y_irrig_pot_kg_ha"][:, None]).sum(axis=0)
        ok = np.isfinite(ic_obs[c.id])
        if ok.sum() >= 20:
            a, b = ic_obs[c.id][ok], pot[ok]
            val[c.id] = {
                "n": int(ok.sum()), "obs_mean": round(float(a.mean()), 0), "pot_mean": round(float(b.mean()), 0),
                "gap_pct": round(float((b.mean() - a.mean()) / max(b.mean(), 1.0) * 100.0), 1),
                "r_pot_vs_obs": round(float(np.corrcoef(a, b)[0, 1]), 3) if a.std() > 0 and b.std() > 0 else 0.0,
            }

    gp = [(r["gw_overdraft_mm"], r["grace_tws_mm_yr"]) for r in records if r["grace_tws_mm_yr"] is not None and r["irrig_demand_mm"] > 0]
    grace_check = None
    if len(gp) >= 50:
        x = np.array([p[0] for p in gp])
        y = np.array([p[1] for p in gp])
        grace_check = {"n": len(gp), "pearson_r_overdraft_vs_tws": round(float(np.corrcoef(x, y)[0, 1]), 3), "note": "Negative r confirms higher modeled groundwater overdraft aligns with faster GRACE-FO TWS decline."}

    summary = {
        "version": "0.2.1",
        "generated_utc": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "n_districts": len(records),
        "n_icrisat_exact": ic_match_types.count("exact"),
        "n_icrisat_shared": ic_match_types.count("shared"),
        "n_icrisat_districts": len(ic_keys),
        "crop_area_mha": {c.id: round(float(ic_areas[c.id].sum()) / 1000.0, 2) for c in CROPS},
        "n_overdraft_districts": int((gw_overdraft_mm > 0).sum()),
        "total_gw_overdraft_km3_yr": round(float(np.sum(gw_overdraft_mm * dist_area_ha * 10.0) / 1e9), 2),
        "nw_wheat_mar_heat_days": {"mean_30yr": round(float(mean_mar_hd[nw_mask].mean()), 1), "y2022": round(float(heat_by_year[2022][0][nw_mask].mean()), 1)},
        "benchmark_years": BENCHMARK_YEARS,
        "validation": val,
        "grace_cross_check": grace_check,
        "crops": [c.to_dict() for c in CROPS],
    }

    (DERIVED / "districts_641_agrisim.json").write_text(json.dumps({"summary": summary, "districts": records}, separators=(",", ":")))
    (DERIVED / "crop_replay_30yr.json").write_text(json.dumps(replay_years, indent=2))
    (DERIVED / "agrisim_summary.json").write_text(json.dumps(summary, indent=2))

    # Build compact weekly climate_years.json for 'mean' + 6 benchmark years (rounded 1 dec)
    clim_years: dict[str, dict[str, list[Any]]] = {}
    def _pack_year(r_mat, p_mat, mh_vec, jh_vec):
        dmap = {}
        for step in range(n_d):
            cc = str(records[step]["censuscode"])
            r_wk = [round(float(r_mat[k:k+7, step].mean()), 1) for k in range(0, 364, 7)]
            p_wk = [round(float(p_mat[k:k+7, step].mean()), 1) for k in range(0, 364, 7)]
            dmap[cc] = [r_wk, p_wk, round(float(mh_vec[step]), 1), round(float(jh_vec[step]), 1)]
        return dmap

    clim_years["mean"] = _pack_year(clim_rain, clim_pet, mean_mar_hd, mean_jjas_hn)
    for yr in BENCHMARK_YEARS:
        ym = np.where(years == yr)[0][:365]
        clim_years[str(yr)] = _pack_year(rain_d[ym], pet_d[ym], heat_by_year[yr][0], heat_by_year[yr][1])

    # Export clean web/data/
    (WEB_DATA / "districts_agrisim.json").write_text(json.dumps({"summary": summary, "districts": records}, separators=(",", ":")))
    (WEB_DATA / "climate_weekly.json").write_text(json.dumps({cc: [v[0], v[1]] for cc, v in clim_years["mean"].items()}, separators=(",", ":")))
    (WEB_DATA / "climate_years.json").write_text(json.dumps(clim_years, separators=(",", ":")))
    (WEB_DATA / "crop_replay_30yr.json").write_text(json.dumps(replay_years, separators=(",", ":")))
    soi_txt = SOI_JSON.read_text().replace("", "").replace("", "")
    (WEB_DATA / "india_soi_boundary.json").write_text(soi_txt)

    cy_mb = (WEB_DATA / "climate_years.json").stat().st_size / (1024 * 1024)
    print(f"Done v0.2! {len(records)} districts | overdraft={summary['total_gw_overdraft_km3_yr']} km3/yr | climate_years={cy_mb:.2f} MB | grace={grace_check}", flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
