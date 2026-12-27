# IndiaAgriSim

> **Sources:** IMD, NASA POWER, SoilGrids, ICRISAT (to 2017). **Limits:** modelled yields do not match real ones and all irrigation is counted as groundwater, so overdraft is probably overstated; not for farm or policy use.

641-district, 8-crop daily **soil-moisture, radiation, terminal-heat & yield-gap simulator** for India — completing the open biophysical trilogy with [IndiaWaterSim](https://sanh2o.github.io/india-water-sim/) and [IndiaLithoSoil](https://sanh2o.github.io/india-litho-soil/).

## Live Simulator

**https://sanh2o.github.io/india-agri-sim/**

## What's Inside

- **FAO-56 Daily Root-Zone Bucket (`1996–2025`):** 641 districts × 8 anchor crops (Kharif Rice, Rabi Wheat, Maize, Cotton, Soybean, Pearl Millet, Chickpea, Sugarcane) forced by 30 years of daily IMD rainfall & PET.
- **NASA POWER PAR Radiation Scaling:** Monthly `ALLSKY_SFC_PAR_TOT` climatology capturing monsoon cloud attenuation across Konkan/NE vs. arid NW India.
- **Terminal Heat & Night-Respiration Stress:** Daily IMD `Tmax > 34 °C` (Feb 15–Apr 5) wheat/chickpea stress + Kharif `Tmin > 25 °C` rice night respiration, with interactive benchmark year replay (`2002`, `2009`, `2015`, `2018`, `2019`, `2022`).
- **Soil–Geology Coupling (`IndiaLithoSoil`):** `PAWC`, coarse rock fragments, `pH`/`SOC` modifiers, 2:1 smectite monsoon waterlogging, and aquifer-specific renewable recharge.
- **Borrowed-Grain Overdraft Cross-Check:** Modeled irrigation deficit vs. 20-year orbital **GRACE/GRACE-FO TWS trend** (Kvas et al. 2024, *GJI*).
- **Interactive What-If Lab:** Pure-JS mirror of `agrisim/engine.py` with irrigation tech, AWD rice, lime + rock-P, broad-bed drainage, SOC mulch, early zero-till/heat-tolerant seed, and arid-basin crop-swap sliders.

## License

MIT License (code). Underlying open datasets remain under their respective provider licenses (NASA POWER, ISRIC SoilGrids CC BY 4.0, IMD, ICRISAT DLD, DataMeet, Survey of India boundary frame, Kvas et al. 2024).
