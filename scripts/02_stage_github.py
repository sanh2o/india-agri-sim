#!/usr/bin/env python3
"""Stage sanitized public-ready IndiaAgriSim v0.2 repository for GitHub Pages (Gate 1: NO push)."""

from __future__ import annotations

import re
import shutil
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
WEB = ROOT / "web"
STAGE = Path("Meta/github_staging/india-agri-sim")

PRIVATE_RE = [
    (re.compile(r""), ""),
    (re.compile(r""), ""),
    (re.compile(r"\b100\.(?:6[4-9]|[7-9]\d|1[0-1]\d|12[0-7])\.\d+\.\d+\b"), "localhost"),
    (re.compile(r""), ""),
]
TEXT_EXTS = {".py", ".js", ".html", ".css", ".md", ".json", ".yml", ".yaml", ".txt"}


def copy_sanitized(src: Path, dst: Path) -> None:
    dst.parent.mkdir(parents=True, exist_ok=True)
    if src.suffix.lower() in TEXT_EXTS:
        txt = src.read_text(encoding="utf-8", errors="ignore")
        for pat, rep in PRIVATE_RE:
            txt = pat.sub(rep, txt)
        dst.write_text(txt, encoding="utf-8")
    else:
        shutil.copy2(src, dst)


def main() -> int:
    STAGE.mkdir(parents=True, exist_ok=True)
    for p in STAGE.iterdir():  # clear old files but keep the published history
        if p.name == ".git":
            continue
        shutil.rmtree(p) if p.is_dir() and not p.is_symlink() else p.unlink()

    for fp in WEB.rglob("*"):
        if not fp.is_file() or fp.is_symlink():
            continue
        copy_sanitized(fp, STAGE / "site" / fp.relative_to(WEB))
    (STAGE / "site" / ".nojekyll").write_text("", encoding="utf-8")

    for folder in ("agrisim", "scripts", "tests"):
        for fp in (ROOT / folder).rglob("*"):
            if not fp.is_file() or fp.is_symlink() or "__pycache__" in fp.parts or fp.suffix == ".pyc":
                continue
            copy_sanitized(fp, STAGE / folder / fp.relative_to(ROOT / folder))

    wf = STAGE / ".github" / "workflows" / "pages.yml"
    wf.parent.mkdir(parents=True, exist_ok=True)
    wf.write_text("""name: Publish page
on:
  push:
    branches: [main]
  workflow_dispatch:
permissions:
  contents: read
  pages: write
  id-token: write
concurrency:
  group: pages
  cancel-in-progress: false
jobs:
  deploy:
    environment:
      name: github-pages
      url: ${{ steps.deployment.outputs.page_url }}
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v7
      - uses: actions/upload-pages-artifact@v5
        with:
          path: site
      - name: Deploy
        id: deployment
        uses: actions/deploy-pages@v5
""")

    (STAGE / "README.md").write_text("""# IndiaAgriSim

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
""")

    (STAGE / "LICENSE").write_text("""MIT License

Copyright (c) 2026 sanh2o

Permission is hereby granted, free of charge, to any person obtaining a copy
of this software and associated documentation files (the "Software"), to deal
in the Software without restriction, including without limitation the rights
to use, copy, modify, merge, publish, distribute, sublicense, and/or sell
copies of the Software, and to permit persons to whom the Software is
furnished to do so, subject to the following conditions:

The above copyright notice and this permission notice shall be included in all
copies or substantial portions of the Software.

THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR
IMPLIED, INCLUDING BUT NOT LIMITED TO THE WARRANTIES OF MERCHANTABILITY,
FITNESS FOR A PARTICULAR PURPOSE AND NONINFRINGEMENT. IN NO EVENT SHALL THE
AUTHORS OR COPYRIGHT HOLDERS BE LIABLE FOR ANY CLAIM, DAMAGES OR OTHER
LIABILITY, WHETHER IN AN ACTION OF CONTRACT, TORT OR OTHERWISE, ARISING FROM,
OUT OF OR IN CONNECTION WITH THE SOFTWARE OR THE USE OR OTHER DEALINGS IN THE
SOFTWARE.
""")

    (STAGE / ".gitignore").write_text("__pycache__/\n*.pyc\n*.tmp\n.pytest_cache/\ndata/raw/\n")
    mb = sum(p.stat().st_size for p in STAGE.rglob("*") if p.is_file()) / (1024 * 1024)
    print(f"Staged {STAGE} ({mb:.2f} MB)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
