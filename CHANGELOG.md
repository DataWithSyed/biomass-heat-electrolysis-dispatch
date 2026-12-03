# Changelog

## 0.2.0 - 2026-12-03

- **O5 ex-ante rolling dispatch** (`bhed.strategies.RollingExAnte`, `lookahead_forecast`): the O4 48 h LP / 24 h commit / SOC carry-over, but only the committed day's prices are known; the look-ahead day is forecast from past prices (`weekly`, `persistence`) or dropped (`myopic`). Strategy names `O5_exante_weekly`, `O5_exante_persistence`, `O5_myopic_24h` in `run_strategy` / `settle_constant`.
- `scripts/run_exante.py`: main window (all configs), storage sweep 6/12/24/48 h, and eight Nov-Oct years 2018/19-2025/26 of Energy-Charts DE-LU prices (CC BY 4.0, 70,873 h cached). O5 weekly keeps 89.8 % of the O3 saving on the main window (O4 92.8 %) and 85.1 % on average over eight years (O4 91.1 %); ex-ante costs `oxy_full` +1.9 EUR/MWh_heat on the main window and +8.8 in 2021/22. New figure `figures/04_exante_lookahead.png`.
- 5 new tests (15 in total): the forecast never reads an hour after the committed block, `forecast="perfect"` reproduces O4, O5 strategies are feasible and bounded by O3 and O1.

## 0.1.0 - 2026-11-06

- O1-O4 electrolyser dispatch on real DE-LU day-ahead prices; storage and capacity sweeps.
