"""Vectorized daily root-zone soil-moisture bucket, radiation ceiling & heat-stress engine."""

from __future__ import annotations

import numpy as np

from .crops import CropSpec, kc_curve


def soil_modifier(
    ph: np.ndarray,
    soc_g_kg: np.ndarray,
    cfvo_pct: np.ndarray,
    crop: CropSpec,
    *,
    apply_lime: bool = False,
    apply_soc_mulch: bool = False,
) -> np.ndarray:
    """Multiplicative soil quality factor (0.50..1.04) from pH, SOC, and rock fragments."""
    ph_eff = np.where(apply_lime & (ph < 6.0), np.minimum(6.3, ph + 0.7), ph)
    below = np.maximum(0.0, crop.ph_opt_min - ph_eff)
    above = np.maximum(0.0, ph_eff - crop.ph_opt_max)
    f_ph = np.clip(1.0 - 0.14 * below - 0.10 * above, 0.62, 1.0)

    soc_eff = soc_g_kg * (1.18 if apply_soc_mulch else 1.0)
    f_soc = np.clip(0.86 + 0.012 * np.minimum(soc_eff, 18.0), 0.86, 1.04)

    f_cfvo = np.clip(1.0 - 0.008 * np.maximum(0.0, cfvo_pct - 15.0), 0.76, 1.0)
    return np.clip(f_ph * f_soc * f_cfvo, 0.50, 1.04)


def heat_modifier(
    crop: CropSpec,
    mar_heat_days_34: np.ndarray,
    jjas_hot_nights_25: np.ndarray,
    *,
    apply_heat_tol: bool = False,
) -> np.ndarray:
    """Penalty fraction (0..0.35) from terminal March heat (>34C) or warm Kharif nights (>25C)."""
    if crop.id == "wheat":
        pen = np.clip(0.0085 * np.maximum(0.0, mar_heat_days_34 - 8.0), 0.0, 0.35)
    elif crop.id == "chickpea":
        pen = np.clip(0.0055 * np.maximum(0.0, mar_heat_days_34 - 10.0), 0.0, 0.25)
    elif crop.id == "rice":
        pen = np.clip(0.0022 * np.maximum(0.0, jjas_hot_nights_25 - 35.0), 0.0, 0.20)
    elif crop.id == "sugarcane":
        pen = np.clip(0.0030 * np.maximum(0.0, mar_heat_days_34 - 25.0), 0.0, 0.15)
    else:
        pen = np.zeros_like(mar_heat_days_34, dtype=np.float64)
    if apply_heat_tol:
        pen = pen * 0.55  # 45% reduction via early zero-till sowing & heat-tolerant genetics
    return pen


def simulate_crop_year(
    rain_365: np.ndarray,         # (365, N) daily rain mm
    pet_365: np.ndarray,          # (365, N) daily PET mm
    pawc_mm_m: np.ndarray,        # (N,) mm/m
    cfvo_pct: np.ndarray,         # (N,) % vol
    clay_min_code: np.ndarray,    # (N,) 1=smectite
    ph: np.ndarray,               # (N,)
    soc_g_kg: np.ndarray,         # (N,)
    crop: CropSpec,
    *,
    par_factor: np.ndarray | None = None,
    mar_heat_days_34: np.ndarray | None = None,
    jjas_hot_nights_25: np.ndarray | None = None,
    irrig_eff: float = 0.55,
    awd_rice: bool = False,
    apply_lime: bool = False,
    apply_bbf_drain: bool = False,
    apply_soc_mulch: bool = False,
    apply_heat_tol: bool = False,
) -> dict[str, np.ndarray]:
    """Run 365-day root-zone bucket across N districts for one crop-year with PAR & heat stress."""
    n = rain_365.shape[1]
    kc = np.array(kc_curve(crop), dtype=np.float32)
    zr_eff = crop.zr_m * np.clip(1.0 - 0.012 * np.maximum(0.0, cfvo_pct - 10.0), 0.55, 1.0)
    pawc_eff = np.maximum(50.0, pawc_mm_m) * (1.12 if apply_soc_mulch else 1.0)
    taw = np.maximum(45.0, pawc_eff * zr_eff)
    raw = crop.p_depl * taw

    kc_scale = 0.78 if (awd_rice and crop.id == "rice") else 1.0
    is_smec = (clay_min_code == 1) & crop.waterlog_sensitive

    sm = 0.55 * taw
    etc_sum = np.zeros(n, dtype=np.float64)
    eta_sum = np.zeros(n, dtype=np.float64)
    rain_sum = np.zeros(n, dtype=np.float64)
    wl_days = np.zeros(n, dtype=np.float64)

    for k in range(crop.len_days):
        d = (crop.sow_doy - 1 + k) % 365
        p_day = np.maximum(0.0, rain_365[d])
        pet_day = np.maximum(0.0, pet_365[d])
        etc = kc[d] * kc_scale * pet_day
        sm_in = sm + p_day
        if crop.waterlog_sensitive:
            wl = is_smec & (sm_in >= 0.96 * taw) & (p_day > 35.0)
            wl_days += wl.astype(np.float64)
        sm = np.minimum(taw, sm_in)
        dr = taw - sm
        ks = np.where(dr <= raw, 1.0, np.maximum(0.0, sm / np.maximum(taw - raw, 1.0)))
        eta = np.minimum(sm, etc * ks)
        sm = np.maximum(0.0, sm - eta)

        etc_sum += etc
        eta_sum += eta
        rain_sum += p_day

    rel_deficit = np.clip(1.0 - eta_sum / np.maximum(etc_sum, 1.0), 0.0, 1.0)
    f_water = np.clip(1.0 - crop.ky * rel_deficit, 0.08, 1.0)

    wl_rate = 0.008 if apply_bbf_drain else 0.025
    wl_pen = np.clip(wl_days * wl_rate, 0.0, 0.30)
    f_wl = 1.0 - wl_pen

    f_soil = soil_modifier(ph, soc_g_kg, cfvo_pct, crop, apply_lime=apply_lime, apply_soc_mulch=apply_soc_mulch)

    if mar_heat_days_34 is None:
        mar_heat_days_34 = np.zeros(n, dtype=np.float64)
    if jjas_hot_nights_25 is None:
        jjas_hot_nights_25 = np.zeros(n, dtype=np.float64)
    heat_pen = heat_modifier(crop, mar_heat_days_34, jjas_hot_nights_25, apply_heat_tol=apply_heat_tol)
    f_heat = 1.0 - heat_pen

    pf = np.ones(n, dtype=np.float64) if par_factor is None else np.asarray(par_factor, dtype=np.float64)
    y_pot_rad = crop.y_pot_kg_ha * pf

    y_rainfed = y_pot_rad * f_water * f_wl * f_soil * f_heat
    y_irrig_pot = y_pot_rad * f_wl * f_soil * f_heat

    net_irrig_mm = np.maximum(0.0, etc_sum - eta_sum)
    gross_irrig_mm = net_irrig_mm / max(0.35, min(0.95, irrig_eff))

    return {
        "y_rainfed_kg_ha": y_rainfed,
        "y_irrig_pot_kg_ha": y_irrig_pot,
        "etc_mm": etc_sum,
        "eta_mm": eta_sum,
        "season_rain_mm": rain_sum,
        "net_irrig_mm": net_irrig_mm,
        "gross_irrig_mm": gross_irrig_mm,
        "waterlog_penalty_pct": wl_pen * 100.0,
        "soil_penalty_pct": np.maximum(0.0, (1.0 - f_soil) * 100.0),
        "heat_penalty_pct": heat_pen * 100.0,
    }
