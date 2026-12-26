/* IndiaAgriSim v0.2 — Pure-JS daily root-zone bucket, PAR ceiling & heat-stress engine */
(function () {
  "use strict";

  function buildKc(crop) {
    const kc = new Float32Array(365);
    const L = crop.len_days;
    const lIni = Math.max(1, Math.round(L * 0.20));
    const lDev = Math.max(1, Math.round(L * 0.25));
    const lMid = Math.max(1, Math.round(L * 0.35));
    const lEnd = Math.max(1, L - lIni - lDev - lMid);
    for (let k = 0; k < L; k++) {
      const d = (crop.sow_doy - 1 + k) % 365;
      let v;
      if (k < lIni) v = crop.kc_ini;
      else if (k < lIni + lDev) v = crop.kc_ini + (crop.kc_mid - crop.kc_ini) * (k - lIni) / lDev;
      else if (k < lIni + lDev + lMid) v = crop.kc_mid;
      else v = crop.kc_mid + (crop.kc_end - crop.kc_mid) * (k - lIni - lDev - lMid) / lEnd;
      kc[d] = v;
    }
    return kc;
  }

  function soilModifier(d, crop, opts) {
    const phEff = (opts.lime && d.ph < 6.0) ? Math.min(6.3, d.ph + 0.7) : d.ph;
    const below = Math.max(0, crop.ph_opt_min - phEff);
    const above = Math.max(0, phEff - crop.ph_opt_max);
    const fPh = Math.max(0.62, Math.min(1.0, 1.0 - 0.14 * below - 0.10 * above));
    const socEff = d.soc_g_kg * (opts.mulch ? 1.18 : 1.0);
    const fSoc = Math.max(0.86, Math.min(1.04, 0.86 + 0.012 * Math.min(socEff, 18.0)));
    const fCfvo = Math.max(0.76, Math.min(1.0, 1.0 - 0.008 * Math.max(0, d.cfvo_pct - 15.0)));
    return Math.max(0.50, Math.min(1.04, fPh * fSoc * fCfvo));
  }

  function heatPenalty(crop, marHeatDays, jjasHotNights, opts) {
    let pen = 0;
    if (crop.id === "wheat") pen = Math.max(0, Math.min(0.35, 0.0085 * Math.max(0, marHeatDays - 8)));
    else if (crop.id === "chickpea") pen = Math.max(0, Math.min(0.25, 0.0055 * Math.max(0, marHeatDays - 10)));
    else if (crop.id === "rice") pen = Math.max(0, Math.min(0.20, 0.0022 * Math.max(0, jjasHotNights - 35)));
    else if (crop.id === "sugarcane") pen = Math.max(0, Math.min(0.15, 0.0030 * Math.max(0, marHeatDays - 25)));
    if (opts.heatTol) pen *= 0.55;
    return pen;
  }

  function simulateDistrictYear(district, yearClim, crop, opts) {
    const rWk = yearClim[0];
    const pWk = yearClim[1];
    const marHeat = yearClim.length > 2 ? yearClim[2] : (district.mar_heat_days_34 || 0);
    const jjasNights = yearClim.length > 3 ? yearClim[3] : (district.jjas_hot_nights_25 || 0);
    const kc = buildKc(crop);
    const zrEff = crop.zr_m * Math.max(0.55, Math.min(1.0, 1.0 - 0.012 * Math.max(0, district.cfvo_pct - 10.0)));
    const pawcEff = Math.max(50, district.pawc_mm_m) * (opts.mulch ? 1.12 : 1.0);
    const taw = Math.max(45, pawcEff * zrEff);
    const raw = crop.p_depl * taw;
    const kcScale = (opts.awd && crop.id === "rice") ? 0.78 : 1.0;
    const isSmec = (district.clay_min_code === 1) && crop.waterlog_sensitive;

    let sm = 0.55 * taw;
    let etcSum = 0, etaSum = 0, rainSum = 0, wlDays = 0;
    const trace = { rain: [], pet: [], smPct: [], etc: [], eta: [] };
    const active = new Uint8Array(365);
    for (let k = 0; k < crop.len_days; k++) active[(crop.sow_doy - 1 + k) % 365] = 1;

    for (let d = 0; d < 365; d++) {
      const w = Math.min(51, Math.floor(d / 7));
      const pDay = Math.max(0, rWk[w] || 0);
      const petDay = Math.max(0, pWk[w] || 0);
      let etc = 0, eta = 0;
      if (active[d]) {
        etc = kc[d] * kcScale * petDay;
        const smIn = sm + pDay;
        if (crop.waterlog_sensitive && isSmec && smIn >= 0.96 * taw && pDay > 35) wlDays += 1;
        sm = Math.min(taw, smIn);
        const dr = taw - sm;
        const ks = dr <= raw ? 1.0 : Math.max(0, sm / Math.max(taw - raw, 1.0));
        eta = Math.min(sm, etc * ks);
        sm = Math.max(0, sm - eta);
        etcSum += etc;
        etaSum += eta;
        rainSum += pDay;
      } else {
        sm = Math.max(0, Math.min(taw, sm + pDay - 0.35 * petDay));
      }
      if (d % 7 === 3) {
        trace.rain.push(pDay);
        trace.pet.push(petDay);
        trace.smPct.push((sm / taw) * 100);
        trace.etc.push(etc);
        trace.eta.push(eta);
      }
    }

    const relDef = Math.max(0, Math.min(1, 1 - etaSum / Math.max(etcSum, 1)));
    const fWater = Math.max(0.08, Math.min(1, 1 - crop.ky * relDef));
    const fWl = 1 - Math.min(0.30, wlDays * (opts.bbf ? 0.008 : 0.025));
    const fSoil = soilModifier(district, crop, opts);
    const hPen = heatPenalty(crop, marHeat, jjasNights, opts);
    const fHeat = 1 - hPen;
    const pf = crop.season === "kharif" ? (district.pf_kh || 1) : (crop.season === "rabi" ? (district.pf_rb || 1) : (district.pf_an || 1));
    const yPotRad = crop.y_pot_kg_ha * pf;

    const yRainfed = yPotRad * fWater * fWl * fSoil * fHeat;
    const yIrrigPot = yPotRad * fWl * fSoil * fHeat;
    const netIrrig = Math.max(0, etcSum - etaSum);
    const grossIrrig = netIrrig / Math.max(0.35, Math.min(0.95, opts.irrigEff));
    return {
      taw: Math.round(taw),
      etcSum: Math.round(etcSum),
      etaSum: Math.round(etaSum),
      rainSum: Math.round(rainSum),
      netIrrig: Math.round(netIrrig),
      grossIrrig: Math.round(grossIrrig),
      yRainfed: Math.round(yRainfed),
      yIrrigPot: Math.round(yIrrigPot),
      soilPenPct: Math.round(Math.max(0, 1 - fSoil) * 1000) / 10,
      wlPenPct: Math.round((1 - fWl) * 1000) / 10,
      heatPenPct: Math.round(hPen * 1000) / 10,
      marHeatDays: Math.round(marHeat * 10) / 10,
      trace,
    };
  }

  function computeSwapImpact(districts, swapFrac, irrigEff, awd) {
    let savedKm3 = 0;
    let baseKcal = 0, newKcal = 0;
    const aridDists = districts.filter((d) => d.gw_overdraft_mm > 15 || d.rain_mm < 750);
    for (const d of aridDists) {
      const rice = d.crops.rice;
      const cane = d.crops.sugarcane;
      const mil = d.crops.pearl_millet;
      const soy = d.crops.soybean;
      if (rice && rice.area_kha > 0) {
        const swappedHa = rice.area_kha * 1000 * swapFrac;
        const riceMm = (rice.irrig_mm * (awd ? 0.78 : 1.0)) * (0.55 / irrigEff);
        const milMm = (mil.irrig_mm || 0) * (0.55 / irrigEff);
        savedKm3 += swappedHa * 10 * Math.max(0, riceMm - milMm) / 1e9;
        baseKcal += swappedHa * (rice.y_act || rice.y_rf) * 3580;
        newKcal += swappedHa * (mil.y_act || mil.y_rf) * 3610;
      }
      if (cane && cane.area_kha > 0) {
        const swappedHa = cane.area_kha * 1000 * swapFrac;
        const caneMm = cane.irrig_mm * (0.55 / irrigEff);
        const soyMm = (soy.irrig_mm || 0) * (0.55 / irrigEff);
        savedKm3 += swappedHa * 10 * Math.max(0, caneMm - soyMm) / 1e9;
      }
    }
    const deltaKcalPct = baseKcal > 0 ? ((newKcal - baseKcal) / baseKcal) * 100 : 0;
    return {
      aridDistrictCount: aridDists.length,
      savedKm3Yr: Math.round(savedKm3 * 100) / 100,
      riceToMilletKcalDeltaPct: Math.round(deltaKcalPct * 10) / 10,
    };
  }

  const API = { simulateDistrictYear, computeSwapImpact, buildKc };
  if (typeof module !== "undefined" && module.exports) module.exports = API;
  else window.AgriEngine = API;
})();
