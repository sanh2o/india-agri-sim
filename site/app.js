/* IndiaAgriSim v0.2 — Observatory App Controller */
(function () {
  "use strict";
  const S = { data: null, soi: null, climYears: null, replay: null, crop: "rice", metric: "y_rf", pinnedCC: null };

  const LON_MIN = 68.0, LON_MAX = 97.6, LAT_MIN = 6.0, LAT_MAX = 37.6;

  function rampColor(t, stops) {
    const x = Math.max(0, Math.min(1, t));
    for (let i = 0; i < stops.length - 1; i++) {
      const a = stops[i], b = stops[i + 1];
      if (x >= a[0] && x <= b[0]) {
        const u = (x - a[0]) / Math.max(b[0] - a[0], 1e-6);
        return `rgb(${Math.round(a[1][0] + (b[1][0] - a[1][0]) * u)},${Math.round(a[1][1] + (b[1][1] - a[1][1]) * u)},${Math.round(a[1][2] + (b[1][2] - a[1][2]) * u)})`;
      }
    }
    const c = stops[stops.length - 1][1];
    return `rgb(${c[0]},${c[1]},${c[2]})`;
  }

  const RAMPS = {
    yield: [[0, [196, 98, 70]], [0.45, [218, 186, 110]], [0.78, [96, 152, 108]], [1, [33, 94, 70]]],
    water: [[0, [232, 232, 214]], [0.4, [138, 185, 194]], [0.75, [54, 118, 152]], [1, [28, 62, 110]]],
    warn: [[0, [224, 224, 206]], [0.35, [228, 174, 104]], [0.7, [190, 86, 56]], [1, [118, 30, 28]]],
    solar: [[0, [120, 146, 158]], [0.45, [222, 204, 138]], [0.78, [224, 148, 68]], [1, [176, 72, 36]]],
  };

  function metricVal(d) {
    const cr = d.crops[S.crop];
    if (S.metric === "y_rf") return cr.y_rf;
    if (S.metric === "y_act") return cr.y_act;
    if (S.metric === "irrig_mm") return cr.irrig_mm;
    if (S.metric === "overdraft") return d.gw_overdraft_mm;
    if (S.metric === "soil_pct") return cr.soil_pct;
    if (S.metric === "heat_pct") return cr.heat_pct;
    if (S.metric === "par") {
      const cObj = S.data.summary.crops.find((x) => x.id === S.crop);
      return cObj && cObj.season === "rabi" ? d.par_rabi_wm2 : (cObj && cObj.season === "annual" ? d.par_annual_wm2 : d.par_kharif_wm2);
    }
    return null;
  }

  function renderMap() {
    const c = document.getElementById("agriCanvas");
    const ctx = c.getContext("2d");
    const W = c.width, H = c.height;
    const sx = (lon) => ((lon - LON_MIN) / (LON_MAX - LON_MIN)) * W;
    const sy = (lat) => ((LAT_MAX - lat) / (LAT_MAX - LAT_MIN)) * H;

    ctx.fillStyle = "#efeae0";
    ctx.fillRect(0, 0, W, H);
    if (S.soi && S.soi.outer_rings) {
      ctx.fillStyle = "#f9f7f2";
      ctx.beginPath();
      for (const ring of S.soi.outer_rings) {
        ring.forEach((pt, i) => (i === 0 ? ctx.moveTo(sx(pt[0]), sy(pt[1])) : ctx.lineTo(sx(pt[0]), sy(pt[1]))));
        ctx.closePath();
      }
      ctx.fill("evenodd");
    }

    const vals = S.data.districts.map(metricVal).filter((v) => v != null && isFinite(v));
    const mn = (S.metric === "overdraft" || S.metric === "heat_pct") ? 0 : Math.min(...vals);
    const mx = S.metric === "overdraft" ? 180 : Math.max(...vals, mn + 1);
    const rmp = S.metric === "irrig_mm" ? RAMPS.water : (S.metric === "par" ? RAMPS.solar : ((S.metric === "overdraft" || S.metric === "soil_pct" || S.metric === "heat_pct") ? RAMPS.warn : RAMPS.yield));

    for (const d of S.data.districts) {
      const v = metricVal(d);
      const col = v == null ? "#d7d2c6" : rampColor((v - mn) / Math.max(mx - mn, 1), rmp);
      const x = sx(d.lon), y = sy(d.lat);
      const rad = Math.max(4.5, Math.min(13, Math.sqrt(d.area_km2 || 4000) * 0.11));
      ctx.beginPath();
      ctx.arc(x, y, rad, 0, Math.PI * 2);
      ctx.fillStyle = col;
      ctx.globalAlpha = 0.88;
      ctx.fill();
      ctx.globalAlpha = 1.0;
      if (d.censuscode === S.pinnedCC) {
        ctx.lineWidth = 2.4; ctx.strokeStyle = "#1c1b18"; ctx.stroke();
      }
    }

    if (S.soi) {
      ctx.strokeStyle = "rgba(28,27,24,0.22)"; ctx.lineWidth = 0.7; ctx.beginPath();
      for (const st of S.soi.states || []) for (const ring of st.rings || []) ring.forEach((pt, i) => (i === 0 ? ctx.moveTo(sx(pt[0]), sy(pt[1])) : ctx.lineTo(sx(pt[0]), sy(pt[1]))));
      ctx.stroke();
      ctx.strokeStyle = "rgba(28,27,24,0.78)"; ctx.lineWidth = 1.4; ctx.beginPath();
      for (const ring of S.soi.outer_rings || []) ring.forEach((pt, i) => (i === 0 ? ctx.moveTo(sx(pt[0]), sy(pt[1])) : ctx.lineTo(sx(pt[0]), sy(pt[1]))));
      ctx.stroke();
    }

    const css = rmp.map(([t, [r, g, b]]) => `rgb(${r},${g},${b}) ${Math.round(t * 100)}%`).join(",");
    const unit = S.metric.startsWith("y_") ? "kg/ha" : (S.metric.endsWith("_pct") ? "%" : (S.metric === "par" ? "W/m²" : "mm/yr"));
    document.getElementById("atlasLegend").innerHTML = `<span>${Math.round(mn)} ${unit}</span><span class="grad-bar" style="background:linear-gradient(90deg,${css})"></span><span>${Math.round(mx)} ${unit}</span>`;
  }

  function inspectDistrict(d) {
    if (!d) return;
    const cr = d.crops[S.crop];
    document.getElementById("inspTitle").textContent = `${d.district}, ${d.state}`;
    document.getElementById("inspSub").textContent = `${d.sgfu_short} · ${d.aquifer_archetype.split(" (")[0]} · ${({ exact: "own ICRISAT crop data", shared: `crop area shared from old ${d.icrisat_parent}`, none: "no ICRISAT crop data" })[d.icrisat_match]}`;
    document.getElementById("inspRows").innerHTML = `
      <div class="stack-row"><span>Rainfed / Irrig. Potential</span><b>${cr.y_rf} / ${cr.y_ir} kg/ha</b></div>
      <div class="stack-row"><span>ICRISAT Actual (2013–17)</span><b>${cr.y_act != null ? cr.y_act + " kg/ha" : "—"}</b></div>
      <div class="stack-row"><span>PAR (Kharif / Rabi)</span><b>${d.par_kharif_wm2} / ${d.par_rabi_wm2} W/m²</b></div>
      <div class="stack-row ${d.mar_heat_days_34 > 15 ? "warn" : ""}"><span>Mar &gt;34°C Days · Heat Pen.</span><b>${d.mar_heat_days_34} d · ${cr.heat_pct}%</b></div>
      <div class="stack-row"><span>Season ETc / Gross Irrig.</span><b>${cr.etc_mm} / ${cr.irrig_mm} mm</b></div>
      <div class="stack-row ${d.gw_overdraft_mm > 0 ? "warn" : ""}"><span>Recharge / Overdraft</span><b>${d.renewable_recharge_mm} / ${d.gw_overdraft_mm} mm/yr</b></div>
      <div class="stack-row"><span>PAWC · pH · SOC</span><b>${d.pawc_mm_m} · ${d.ph} · ${d.soc_g_kg}</b></div>
      <div class="stack-row warn"><span>Soil / Waterlog Penalty</span><b>${cr.soil_pct}% / ${cr.wl_pct}%</b></div>
      ${d.grace_tws_mm_yr != null ? `<div class="stack-row ${d.grace_tws_mm_yr < -5 ? "warn" : ""}"><span>GRACE-FO TWS Trend</span><b>${d.grace_tws_mm_yr} mm/yr</b></div>` : ""}
    `;
  }

  function renderReplay() {
    const r = S.replay[S.crop];
    const cObj = S.data.summary.crops.find((c) => c.id === S.crop);
    document.getElementById("replayCropLbl").textContent = cObj.name;
    const W = 380, H = 120, p = 26;
    const mn = Math.min(...r.med_y_rainfed) * 0.9, mx = Math.max(...r.med_y_rainfed) * 1.05;
    const sx = (i) => p + (i / (r.years.length - 1)) * (W - p - 10);
    const sy = (v) => H - p - ((v - mn) / Math.max(mx - mn, 1)) * (H - p - 12);
    const path = r.med_y_rainfed.map((v, i) => `${i === 0 ? "M" : "L"}${sx(i).toFixed(1)},${sy(v).toFixed(1)}`).join(" ");
    const dots = r.years.map((y, i) => [2002, 2009, 2015, 2019, 2022].includes(y) ? `<circle cx="${sx(i)}" cy="${sy(r.med_y_rainfed[i])}" r="3.2" fill="${y === 2019 ? "#2f6b4f" : "#a83c2a"}" /><text x="${sx(i)}" y="${H - 6}" font-size="8.5" text-anchor="middle" fill="#5d594f">${y}</text>` : "").join("");
    document.getElementById("replayChart").innerHTML = `<svg viewBox="0 0 ${W} ${H}"><path d="${path}" fill="none" stroke="#2f6b4f" stroke-width="2"/>${dots}<text x="4" y="18" font-size="9.5" fill="#5d594f">${Math.round(mx)}</text><text x="4" y="${H - p}" font-size="9.5" fill="#5d594f">${Math.round(mn)}</text></svg>`;
  }

  function renderLab() {
    const cc = document.getElementById("labDistrict").value;
    const yr = document.getElementById("labYear").value;
    const d = S.data.districts.find((x) => String(x.censuscode) === cc);
    const cropId = document.getElementById("labCrop").value;
    const crop = S.data.summary.crops.find((c) => c.id === cropId);
    const opts = {
      irrigEff: parseFloat(document.getElementById("labIrrig").value),
      awd: document.getElementById("optAwd").checked,
      lime: document.getElementById("optLime").checked,
      bbf: document.getElementById("optBbf").checked,
      mulch: document.getElementById("optMulch").checked,
      heatTol: document.getElementById("optHeat").checked,
    };
    const yrBucket = (S.climYears[yr] && S.climYears[yr][cc]) || S.climYears.mean[cc] || [Array(52).fill(2), Array(52).fill(4), 0, 0];
    const res = window.AgriEngine.simulateDistrictYear(d, yrBucket, crop, opts);
    document.getElementById("labKpis").innerHTML = `
      <div class="kpi"><b>${res.yRainfed}</b><span>Rainfed kg/ha</span></div>
      <div class="kpi"><b>${res.yIrrigPot}</b><span>Irrig. Pot. kg/ha</span></div>
      <div class="kpi"><b>${res.grossIrrig} mm</b><span>Gross Irrig.</span></div>
      <div class="kpi"><b>${res.heatPenPct}%</b><span>Heat Pen. (${res.marHeatDays}d &gt;34°C)</span></div>
    `;
    const W = 760, H = 220, pL = 42, pR = 20, pB = 26, pT = 18;
    const tr = res.trace;
    const sx = (i) => pL + (i / 51) * (W - pL - pR);
    const maxR = Math.max(...tr.rain, ...tr.etc, 8) * 1.15;
    const syR = (v) => H - pB - (v / maxR) * (H - pT - pB);
    const syS = (v) => H - pB - (v / 100) * (H - pT - pB);
    const bars = tr.rain.map((v, i) => `<rect x="${(sx(i) - 3).toFixed(1)}" y="${syR(v).toFixed(1)}" width="6" height="${(H - pB - syR(v)).toFixed(1)}" fill="rgba(47,122,139,0.35)"/>`).join("");
    const etcP = tr.etc.map((v, i) => `${i === 0 ? "M" : "L"}${sx(i).toFixed(1)},${syR(v).toFixed(1)}`).join(" ");
    const smP = tr.smPct.map((v, i) => `${i === 0 ? "M" : "L"}${sx(i).toFixed(1)},${syS(v).toFixed(1)}`).join(" ");
    document.getElementById("labChart").innerHTML = `<svg viewBox="0 0 ${W} ${H}">
      ${bars}
      <path d="${etcP}" fill="none" stroke="#a83c2a" stroke-width="2" />
      <path d="${smP}" fill="none" stroke="#2f6b4f" stroke-width="2.2" />
      <text x="${pL}" y="12" font-size="10.5" font-weight="700" fill="#2f7a8b">Rain (bars)</text>
      <text x="${pL + 85}" y="12" font-size="10.5" font-weight="700" fill="#a83c2a">Crop ETc</text>
      <text x="${pL + 160}" y="12" font-size="10.5" font-weight="700" fill="#2f6b4f">Soil Moisture % TAW (TAW=${res.taw} mm)</text>
      <text x="${W / 2}" y="${H - 6}" font-size="10" text-anchor="middle" fill="#5d594f">Week of Year (Jan &rarr; Dec) &middot; Scenario: ${yr === "mean" ? "30-yr Mean" : yr}</text>
    </svg>`;

    const swapFrac = parseFloat(document.getElementById("swapSlider").value) / 100;
    document.getElementById("swapVal").textContent = `${Math.round(swapFrac * 100)}%`;
    const sw = window.AgriEngine.computeSwapImpact(S.data.districts, swapFrac, opts.irrigEff, opts.awd);
    document.getElementById("swapOut").innerHTML = `
      <div class="kpi"><b>${sw.savedKm3Yr} km³/yr</b><span>Groundwater Saved (${sw.aridDistrictCount} dry/overdraft dists)</span></div>
      <div class="kpi"><b>${sw.riceToMilletKcalDeltaPct >= 0 ? "+" : ""}${sw.riceToMilletKcalDeltaPct}%</b><span>Rice&rarr;Millet Calorie Delta</span></div>
    `;
  }

  function renderSgfuMatrix() {
    const groups = {};
    for (const d of S.data.districts) {
      if (!groups[d.sgfu_id]) groups[d.sgfu_id] = { name: d.sgfu_short, rows: [] };
      groups[d.sgfu_id].rows.push(d);
    }
    const avg = (arr, fn) => arr.length ? Math.round(arr.reduce((a, b) => a + fn(b), 0) / arr.length) : "—";
    const avg1 = (arr, fn) => arr.length ? (arr.reduce((a, b) => a + fn(b), 0) / arr.length).toFixed(1) : "—";
    document.getElementById("sgfuBody").innerHTML = Object.entries(groups).sort((a, b) => +a[0] - +b[0]).map(([, g]) => {
      const rs = g.rows;
      const gVals = rs.filter((x) => x.grace_tws_mm_yr != null);
      return `<tr><td><b>${g.name}</b></td><td>${rs.length}</td><td>${avg(rs, (x) => x.pawc_mm_m)}</td><td>${avg1(rs, (x) => x.ph)}</td><td>${avg(rs, (x) => x.par_kharif_wm2)}</td><td>${avg1(rs, (x) => x.crops.wheat.heat_pct)}%</td><td>${avg(rs, (x) => x.crops.rice.y_rf)}</td><td>${avg(rs, (x) => x.crops.wheat.y_rf)}</td><td>${avg(rs, (x) => x.gw_overdraft_mm)}</td><td>${gVals.length ? avg1(gVals, (x) => x.grace_tws_mm_yr) : "—"}</td></tr>`;
    }).join("");
  }

  function renderValidation() {
    const sum = S.data.summary;
    const gc = sum.grace_cross_check;
    if (gc) {
      const gb = document.getElementById("graceBanner");
      gb.classList.remove("hidden");
      gb.innerHTML = `<strong>GRACE-FO Satellite Cross-Check:</strong> Across ${gc.n} irrigated districts, modeled Borrowed-Grain overdraft vs. real 20-yr GRACE-FO TWS trend gives <b>r = ${gc.pearson_r_overdraft_vs_tws}</b> (${gc.note})`;
    }
    if (sum.nw_wheat_mar_heat_days) {
      const hb = document.getElementById("heatBanner");
      hb.classList.remove("hidden");
      hb.innerHTML = `<strong>2022 March Wheat Heatwave Check (PB/HR/UP):</strong> Average days above 34 °C (Feb 15–Apr 5) jumped from <b>${sum.nw_wheat_mar_heat_days.mean_30yr} days</b> (30-yr mean) to <b>${sum.nw_wheat_mar_heat_days.y2022} days</b> in 2022.`;
    }
    document.getElementById("valCards").innerHTML = Object.entries(sum.validation).map(([k, v]) =>
      `<div class="kpi"><span>${k.toUpperCase()} (n=${v.n})</span><b>${v.obs_mean} vs ${v.pot_mean}</b><span>Gap ${v.gap_pct}% · r=${v.r_pot_vs_obs}</span></div>`
    ).join("");
  }

  async function init() {
    document.querySelectorAll(".tab-btn").forEach((b) => b.addEventListener("click", () => {
      document.querySelectorAll(".tab-btn").forEach((x) => x.classList.toggle("active", x === b));
      document.querySelectorAll(".tab-panel").forEach((p) => p.classList.toggle("active", p.id === `tab-${b.dataset.tab}`));
    }));

    const [data, soi, climYears, replay] = await Promise.all([
      fetch("data/districts_agrisim.json").then((r) => r.json()),
      fetch("data/india_soi_boundary.json").then((r) => r.json()),
      fetch("data/climate_years.json").then((r) => r.json()),
      fetch("data/crop_replay_30yr.json").then((r) => r.json()),
    ]);
    Object.assign(S, { data, soi, climYears, replay });
    document.getElementById("statOverdraftDists").textContent = data.summary.n_overdraft_districts;
    document.getElementById("statOverdraftKm3").textContent = data.summary.total_gw_overdraft_km3_yr;

    const ac = document.getElementById("atlasCrop"), lc = document.getElementById("labCrop");
    data.summary.crops.forEach((c) => { ac.add(new Option(c.name, c.id)); lc.add(new Option(c.name, c.id)); });
    const ld = document.getElementById("labDistrict");
    data.districts.slice().sort((a, b) => a.district.localeCompare(b.district)).forEach((d) => ld.add(new Option(`${d.district}, ${d.state}`, String(d.censuscode))));
    const defD = data.districts.find((d) => /ludhiana/i.test(d.district)) || data.districts[0];
    S.pinnedCC = defD.censuscode;
    ld.value = String(defD.censuscode);

    ac.addEventListener("change", () => { S.crop = ac.value; renderMap(); inspectDistrict(data.districts.find((x) => x.censuscode === S.pinnedCC)); renderReplay(); });
    document.querySelectorAll("#atlasMetricBar .layer-btn").forEach((b) => b.addEventListener("click", () => {
      S.metric = b.dataset.metric;
      document.querySelectorAll("#atlasMetricBar .layer-btn").forEach((x) => x.classList.toggle("active", x === b));
      renderMap();
    }));

    document.getElementById("agriCanvas").addEventListener("click", (evt) => {
      const rect = evt.target.getBoundingClientRect();
      const lon = LON_MIN + ((evt.clientX - rect.left) / rect.width) * (LON_MAX - LON_MIN);
      const lat = LAT_MAX - ((evt.clientY - rect.top) / rect.height) * (LAT_MAX - LAT_MIN);
      let best = null, bd = 1e9;
      for (const d of data.districts) {
        const dd = (d.lat - lat) ** 2 + (d.lon - lon) ** 2;
        if (dd < bd) { bd = dd; best = d; }
      }
      if (best) { S.pinnedCC = best.censuscode; renderMap(); inspectDistrict(best); }
    });

    ["labDistrict", "labCrop", "labYear", "labIrrig", "optAwd", "optLime", "optBbf", "optMulch", "optHeat", "swapSlider"].forEach((id) => {
      document.getElementById(id).addEventListener("input", renderLab);
      document.getElementById(id).addEventListener("change", renderLab);
    });

    renderMap();
    inspectDistrict(defD);
    renderReplay();
    renderLab();
    renderSgfuMatrix();
    renderValidation();
  }

  init().catch((e) => console.error("IndiaAgriSim init failed:", e));
})();
