"""FAO-56 biophysical parameters for 8 Indian anchor crops & aquifer recharge norms."""

from __future__ import annotations

from dataclasses import asdict, dataclass
from typing import Any


@dataclass(frozen=True)
class CropSpec:
    id: str
    name: str
    season: str            # kharif | rabi | annual
    sow_doy: int           # 1..365
    len_days: int          # total growing duration
    kc_ini: float
    kc_mid: float
    kc_end: float
    zr_m: float            # max effective rooting depth (m)
    p_depl: float          # FAO-56 readily evaporable fraction
    ky: float              # FAO-33 yield response factor to ET deficit
    y_pot_kg_ha: float     # reference climatically attainable irrigated yield (kg/ha)
    kcal_per_kg: float     # food-energy density (0 for fiber)
    protein_g_per_kg: float
    ph_opt_min: float
    ph_opt_max: float
    waterlog_sensitive: bool
    icrisat_yield_col: str
    icrisat_area_col: str
    # Note: sugarcane yield in ICRISAT is often reported as gur/cane equivalent (~6.7 t/ha median = gur/10x cane check)
    is_arid_guzzler: bool = False

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


CROPS: list[CropSpec] = [
    CropSpec("rice", "Kharif Rice", "kharif", 170, 125, 1.05, 1.20, 0.90, 0.60, 0.25, 1.05, 5800.0, 3580.0, 70.0, 5.4, 7.2, False, "RICE YIELD (Kg per ha)", "RICE AREA (1000 ha)", True),
    CropSpec("wheat", "Rabi Wheat", "rabi", 319, 125, 0.35, 1.15, 0.35, 1.10, 0.55, 1.05, 5400.0, 3400.0, 118.0, 6.2, 7.8, True, "WHEAT YIELD (Kg per ha)", "WHEAT AREA (1000 ha)", False),
    CropSpec("maize", "Kharif Maize", "kharif", 168, 110, 0.35, 1.20, 0.50, 1.00, 0.55, 1.15, 6200.0, 3650.0, 94.0, 5.8, 7.5, True, "MAIZE YIELD (Kg per ha)", "MAIZE AREA (1000 ha)", False),
    CropSpec("cotton", "Cotton", "kharif", 166, 155, 0.35, 1.15, 0.60, 1.20, 0.65, 0.85, 950.0, 0.0, 0.0, 6.0, 8.2, True, "COTTON YIELD (Kg per ha)", "COTTON AREA (1000 ha)", False),
    CropSpec("soybean", "Soybean", "kharif", 172, 105, 0.40, 1.15, 0.50, 0.85, 0.50, 0.85, 2400.0, 4460.0, 365.0, 6.0, 7.2, True, "SOYABEAN YIELD (Kg per ha)", "SOYABEAN AREA (1000 ha)", False),
    CropSpec("pearl_millet", "Pearl Millet (Bajra)", "kharif", 175, 92, 0.35, 1.00, 0.35, 1.00, 0.60, 0.70, 2900.0, 3610.0, 116.0, 5.8, 8.2, True, "PEARL MILLET YIELD (Kg per ha)", "PEARL MILLET AREA (1000 ha)", False),
    CropSpec("chickpea", "Chickpea (Chana)", "rabi", 308, 110, 0.40, 1.00, 0.35, 0.90, 0.55, 0.80, 2100.0, 3640.0, 193.0, 6.0, 7.9, True, "CHICKPEA YIELD (Kg per ha)", "CHICKPEA AREA (1000 ha)", False),
    CropSpec("sugarcane", "Sugarcane (gur eq.)", "annual", 1, 365, 0.45, 1.25, 0.75, 1.35, 0.65, 1.00, 11500.0, 3500.0, 0.0, 6.0, 7.8, True, "SUGARCANE YIELD (Kg per ha)", "SUGARCANE AREA (1000 ha)", True),
]

CROP_BY_ID: dict[str, CropSpec] = {c.id: c for c in CROPS}

# Renewable local recharge fraction of annual rainfall by IndiaLithoSoil aquifer archetype (1..6)
AQUIFER_RECHARGE_FRAC: dict[int, float] = {
    0: 0.10,
    1: 0.18,  # Alluvial Unconsolidated
    2: 0.13,  # Gondwana / Purana Sedimentary & Karst
    3: 0.09,  # Deccan Basalt Multi-Flow Trap
    4: 0.07,  # Precambrian Crystalline Hard Rock
    5: 0.12,  # Himalayan / Fold-Thrust Springs
    6: 0.04,  # Arid Sand / Evaporite
}


def kc_curve(crop: CropSpec) -> list[float]:
    """365-day FAO-56 piecewise linear Kc curve indexed 0..364 (day 1 = index 0)."""
    kc = [0.0] * 365
    L = crop.len_days
    l_ini = max(1, int(round(L * 0.20)))
    l_dev = max(1, int(round(L * 0.25)))
    l_mid = max(1, int(round(L * 0.35)))
    l_end = max(1, L - l_ini - l_dev - l_mid)
    for k in range(L):
        d = (crop.sow_doy - 1 + k) % 365
        if k < l_ini:
            v = crop.kc_ini
        elif k < l_ini + l_dev:
            v = crop.kc_ini + (crop.kc_mid - crop.kc_ini) * (k - l_ini) / l_dev
        elif k < l_ini + l_dev + l_mid:
            v = crop.kc_mid
        else:
            v = crop.kc_mid + (crop.kc_end - crop.kc_mid) * (k - l_ini - l_dev - l_mid) / l_end
        kc[d] = round(v, 4)
    return kc
