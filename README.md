# Biomass Heat — Electrolysis Dispatch

Price-dependent operation of the electrolyser and H₂/O₂ storage for oxyfuel biomass
process-heat chains, on **real German (DE-LU) day-ahead prices**.

Part of the [Biomass Process Heat](https://github.com/DataWithSyed/biomass-process-heat)
series. Installs the plant model as a dependency:

```bash
pip install git+https://github.com/DataWithSyed/biomass-heat-plant-model.git
```

## Problem

Oxyfuel gasification with methanation needs a steady H₂ flow (and co-produces surplus O₂).
Running the electrolyser flat at the design point pays the full day-ahead price every hour.
With H₂/O₂ storage — and some electrolyser oversizing — the same average H₂ can be made in
cheap hours. How much does that cut electricity cost (EUR per MWh of process heat)?

## Method

1. **Design point** from [`biomass-heat-plant-model`](https://github.com/DataWithSyed/biomass-heat-plant-model)
   at 10 MW / 1000 °C for `oxy_partial`, `oxy_full`, `oxy_none_elec`.
2. **Prices**: hourly DE-LU day-ahead from the
   [Energy-Charts](https://api.energy-charts.info) API (Fraunhofer ISE), **CC BY 4.0**;
   underlying source Bundesnetzagentur | [SMARD.de](https://www.smard.de).
   Window used here: **2025-10-30 → 2026-10-30** (8,761 h, mean **110.8 EUR/MWh**).
3. **Strategies**
   * **O1 follow-demand** — electrolyser tracks the hourly H₂ need.
   * **O2 price threshold** — run at capacity when price ≤ series median; else draw storage
     (`PriceThreshold` in the plant model).
   * **O3 perfect foresight** — single-horizon LP (HiGHS) minimising electrolyser cost
     subject to H₂/O₂ storage (upper bound).
   * **O4 rolling day-ahead** — 48 h look-ahead LP, commit 24 h, SOC carried between days.
     Its second day uses *realised* prices, i.e. tomorrow's auction result (see v0.2.0).
   * **O5 ex-ante rolling** (v0.2.0) — same LP and SOC carry-over, but only the committed day's
     prices are known; the look-ahead day uses a forecast from past prices: `weekly` (same hour
     one week earlier), `persistence` (repeat the committed day) or `myopic` (no look-ahead).
4. **Sizing**: storage duration (0–48 h of design demand) and electrolyser oversizing
   (1–2 × continuous rating). Agent settlement matches `Plant.simulate` for constant duty
   (fast path + cross-check test).

## Key results (v0.1)

**Base case: 1.5 × electrolyser + 24 h H₂/O₂ storage.** At 1.0 × capacity there is almost
no arbitrage headroom (O3 saves &lt; 1 % vs O1); oversizing is the real lever.

| Config | O1 EUR/MWh_heat | O2 | O3 | O4 | O3 as % of O1 | O3 VWAP EUR/MWh_el |
|---|---|---|---|---|---|---|
| oxy_none_elec | 98.4 | 86.7 | **75.4** | 77.0 | 77 % | 85.0 |
| oxy_partial | 210.1 | 185.7 | **162.3** | 165.8 | 77 % | 85.7 |
| oxy_full | 268.1 | 236.4 | **206.1** | 210.5 | 77 % | 85.3 |

O4 recovers **about 93 %** of the O3 saving (92.8 % for each of the three configs, from `results/dispatch_summary.csv`). Volume-weighted purchase price falls from the
time-weighted mean 110.8 to ~85 EUR/MWh_el under O3.

**Oversizing (oxy_full, O3, 24 h storage):**

| Capacity factor | EUR/MWh_heat | FLH | VWAP EUR/MWh_el |
|---|---|---|---|
| 1.0 × | 266.3 | 8,749 | 110.2 |
| 1.25 × | 226.5 | 6,999 | 93.7 |
| 1.5 × | 206.1 | 5,833 | 85.3 |
| 2.0 × | **178.5** | 4,375 | 73.9 |

**Storage at 1.5 × (oxy_full, O3):** most of the gain arrives by ~6–12 h
(0 h → 267, 6 h → 216, 24 h → 206, 48 h → 203 EUR/MWh_heat).

![Dispatch cost and storage](figures/01_dispatch_cost_and_storage.png)

![Price vs electrolyser week 1](figures/02_price_vs_electrolyser_week.png)

![Capacity oversizing](figures/03_capacity_oversizing.png)

## v0.2.0 — how much of O4 is look-ahead nobody has?

O4 sees tomorrow's day-ahead prices before they are auctioned. O5 removes that: at the time a
delivery day's schedule is fixed, only that day's prices are public. Run on the same main window
and on **eight Nov–Oct years 2018/19 → 2025/26** of DE-LU prices (Energy-Charts, CC BY 4.0;
70,873 h cached in `data/de_lu_da_2018_2026.csv.gz`), `oxy_full`, 1.5 × electrolyser, 24 h storage.

Share of the perfect-foresight (O3) saving vs O1 that each strategy keeps:

| | O4 (realised D+1) | **O5 weekly** | O5 persistence | O5 myopic (24 h) |
|---|---|---|---|---|
| Main window 2025-10-30 → 2026-10-30 (all three configs identical) | 92.8 % | **89.8 %** | 83.9 % | 81.5 % |
| Eight years, mean (min–max) | 91.1 % (87.6–93.5) | **85.1 % (78.9–89.5)** | 78.4 % (73.6–84.6) | 73.1 % (67.0–80.8) |
| 2021/22 (mean price 233 EUR/MWh) | 87.6 % | 78.9 % | 73.6 % | 67.8 % |

* With 24 h storage the look-ahead is worth having even when it is only a forecast: a 48 h LP
  whose second day is last week's prices keeps 8–18 points more of the O3 saving than a 24 h
  myopic plan in every year. With only 6 h storage it does not help (94.1 % vs myopic 95.7 %).
* But O4's published number is optimistic. Ex-ante, `oxy_full` costs **212.4 instead of 210.5
  EUR/MWh_heat** on the main window (+1.9, +0.9 %); the gap grows with price volatility, to
  **+8.8 EUR/MWh_heat** in 2021/22 and +5.7 in 2022/23 (nominal EUR).
* "Repeat today" is a worse look-ahead forecast than "same hour last week" at 12–48 h storage
  (weekday/weekend shape), but slightly better at 6 h, where only the next few hours matter.
* The value of perfect look-ahead rises with storage: at 6 h storage O4 ≈ O3 (99.98 %) and
  ex-ante weekly keeps 94.1 %; at 48 h, 88.6 % vs 86.4 %.

![Ex-ante look-ahead](figures/04_exante_lookahead.png)

Results: `results/exante_main_window.csv`, `exante_main_recovery.csv`, `exante_storage_sweep.csv`,
`exante_storage_recovery.csv`, `exante_multiyear.csv`, `exante_multiyear_recovery.csv`,
`exante_meta.json`. Each 24 h block starts at the series start (23:00 Berlin time on the main
window, 00:00 on the yearly windows), not exactly at a delivery-day boundary; the information
rule (block known, later hours forecast) is the same either way.

## How to run

```bash
python -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
# optional refresh (CC BY 4.0; see attribution in bhed.prices)
python scripts/fetch_prices.py
python scripts/run_dispatch.py
python scripts/run_exante.py          # v0.2.0: O5 ex-ante look-ahead, storage sweep, 8 years (~4 min)
pytest -q
```

## Assumptions and limitations

See [docs/assumptions.md](docs/assumptions.md). Electricity cost only — no biomass fuel
cost, CAPEX or O₂ sales (those belong in `biomass-heat-lcoh`). Constant 10 MW heat duty.
Ideal storage; O3 is an upper bound; O4 carries SOC but sees realised D+1 prices (O5 is the
ex-ante version). The O5 forecasts are deliberately simple (no price model); a better day-ahead
price forecast would sit between O5 weekly and O4. Prices are nominal EUR; no grid charges or levies.

## Licence

MIT. Price data: Energy-Charts.info (Fraunhofer ISE), CC BY 4.0; source SMARD.de.
