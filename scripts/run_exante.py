"""v0.2.0: how much of the O4 result is look-ahead the operator would not have?

O4 optimises a 48 h window on *realised* prices, i.e. it sees tomorrow's day-ahead prices before
they are auctioned. O5 keeps the same rolling 48 h LP / 24 h commit / SOC carry-over but only the
committed day's prices are known; the second day uses a price forecast built from past prices
(``weekly`` = same hour a week earlier, ``persistence`` = repeat the committed day), or no
look-ahead at all (``myopic``). Three parts:

1. main window (the cached 2025-10-30 -> 2026-10-30 prices): all configs, 1.5x / 24 h;
2. storage sensitivity on the main window (oxy_full: 6 / 12 / 24 / 48 h);
3. eight Nov-Oct years 2018/19 - 2025/26 (oxy_full, 1.5x / 24 h) on Energy-Charts DE-LU prices
   (CC BY 4.0; cached by ``--fetch`` into data/de_lu_da_2018_2026.csv.gz).

Electricity cost only, nominal EUR (no deflation), as in v0.1.
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
from bhed.design import design_points  # noqa: E402
from bhed.metrics import summarise  # noqa: E402
from bhed.prices import ATTRIBUTION, fetch_da_prices, load_prices  # noqa: E402
from bhed.sizing import storage_hours_to_mol  # noqa: E402
from bhed.strategies import run_strategy  # noqa: E402

RES, FIG = ROOT / "results", ROOT / "figures"
LONG = ROOT / "data" / "de_lu_da_2018_2026.csv.gz"
STRATS = ["O1_follow_demand", "O3_perfect_foresight", "O4_rolling_day_ahead",
          "O5_exante_weekly", "O5_exante_persistence", "O5_myopic_24h"]
CF, STORAGE_H = 1.5, 24.0


def run(cfg, dp, prices, strat, storage_h=STORAGE_H, cf=CF):
    cap = dp.el_electrolyser_mw * 1e6 * cf
    h2, o2 = storage_hours_to_mol(dp, storage_h)
    m = summarise(run_strategy(cfg, dp, prices, strat, cap, h2, o2), cap, heat_mw=dp.heat_mw)
    assert m["h2_unserved_kg"] < 1e-3, (cfg, strat, m["h2_unserved_kg"])
    return m


def recovery(t: pd.DataFrame, key: list[str]) -> pd.DataFrame:
    """Share of the O1 -> O3 saving each strategy keeps."""
    w = t.pivot_table(index=key, columns="strategy", values="eur_per_mwh_heat")
    for s in STRATS[2:]:
        w[f"{s}_share_of_O3_saving"] = (w["O1_follow_demand"] - w[s]) / (w["O1_follow_demand"] - w["O3_perfect_foresight"])
    return w.reset_index()


def plot_figure(yr_rec: pd.DataFrame, st_rec: pd.DataFrame) -> None:
    fig, ax = plt.subplots(1, 2, figsize=(12, 4.2))
    lab = {"O4_rolling_day_ahead": "O4 rolling, realised D+1 prices", "O5_exante_weekly": "O5 ex-ante, D+1 = last week",
           "O5_exante_persistence": "O5 ex-ante, D+1 = today", "O5_myopic_24h": "O5 myopic, no look-ahead"}
    xs = np.arange(len(yr_rec))
    for i, s in enumerate(lab):
        ax[0].bar(xs + (i - 1.5) * 0.2, 100 * yr_rec[f"{s}_share_of_O3_saving"], 0.2, label=lab[s])
    ax[0].set_xticks(xs, yr_rec["window"], fontsize=8)
    ax[0].set_ylim(50, 108)
    ax[0].set_ylabel("% of perfect-foresight (O3) saving vs O1")
    ax[0].set_title("oxy_full, 1.5x electrolyser, 24 h storage, Nov-Oct years", fontsize=9)
    ax[0].legend(fontsize=7, loc="upper center", ncol=2, framealpha=0.95)
    ax[0].grid(axis="y", alpha=0.3)
    for s in lab:
        ax[1].plot(st_rec["storage_h"], 100 * st_rec[f"{s}_share_of_O3_saving"], "o-", label=lab[s])
    ax[1].set_xlabel("H2/O2 storage [h of design demand]")
    ax[1].set_ylabel("% of O3 saving")
    ax[1].set_title("Storage sensitivity, main window 2025-10-30 -> 2026-10-30", fontsize=9)
    ax[1].grid(alpha=0.3)
    fig.suptitle("How much of the dispatch saving survives without tomorrow's prices? "
                 "(DE-LU day-ahead, Energy-Charts CC BY 4.0)", fontsize=10)
    fig.tight_layout()
    fig.savefig(FIG / "04_exante_lookahead.png", dpi=140)


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--fetch", action="store_true", help="download 2018-10 .. 2026-10 prices first")
    ap.add_argument("--figure-only", action="store_true", help="redraw the figure from results/*.csv")
    a = ap.parse_args()
    if a.figure_only:
        plot_figure(pd.read_csv(RES / "exante_multiyear_recovery.csv"), pd.read_csv(RES / "exante_storage_recovery.csv"))
        return
    print(ATTRIBUTION)
    dps = design_points()
    out = {}
    # 1. main window
    P = load_prices(ROOT / "data" / "de_lu_da_hourly.csv.gz").values
    rows = []
    for cfg, dp in dps.items():
        for s in STRATS:
            m = run(cfg, dp, P, s)
            rows.append({"config": cfg, "strategy": s, **{k: m[k] for k in (
                "eur_per_mwh_heat", "volume_weighted_price_eur_mwh", "electrolyser_flh", "electricity_cost_eur")}})
            print(cfg, s, round(m["eur_per_mwh_heat"], 2))
    main_t = pd.DataFrame(rows)
    main_t.to_csv(RES / "exante_main_window.csv", index=False, float_format="%.4f")
    rec = recovery(main_t, ["config"])
    rec.to_csv(RES / "exante_main_recovery.csv", index=False, float_format="%.4f")
    out["main_window"] = rec.set_index("config").round(4).to_dict(orient="index")
    # 2. storage sensitivity
    rows = []
    for h in (6.0, 12.0, 24.0, 48.0):
        for s in STRATS:
            m = run("oxy_full", dps["oxy_full"], P, s, storage_h=h)
            rows.append({"storage_h": h, "strategy": s, "eur_per_mwh_heat": m["eur_per_mwh_heat"]})
        print("storage", h)
    st = pd.DataFrame(rows)
    st.to_csv(RES / "exante_storage_sweep.csv", index=False, float_format="%.4f")
    st_rec = recovery(st, ["storage_h"])
    st_rec.to_csv(RES / "exante_storage_recovery.csv", index=False, float_format="%.4f")
    out["storage_sweep_oxy_full"] = st_rec.set_index("storage_h").round(4).to_dict(orient="index")
    # 3. eight years
    if a.fetch or not LONG.exists():
        fetch_da_prices("2018-10-01", "2026-10-31", LONG)
    L = load_prices(LONG)
    rows = []
    for y in range(2018, 2026):
        lo = pd.Timestamp(f"{y}-11-01", tz="Europe/Berlin").tz_convert("UTC")
        hi = pd.Timestamp(f"{y + 1}-11-01", tz="Europe/Berlin").tz_convert("UTC")
        w = L[(L.index >= lo) & (L.index < hi)]
        exp = int((hi - lo) / pd.Timedelta(hours=1))
        for s in STRATS:
            m = run("oxy_full", dps["oxy_full"], w.values, s)
            rows.append({"window": f"{y}/{str(y + 1)[2:]}", "hours": len(w), "expected_hours": exp,
                         "mean_price": w.mean(), "price_std": w.std(), "strategy": s,
                         "eur_per_mwh_heat": m["eur_per_mwh_heat"]})
        print("window", y, len(w), exp)
    yr = pd.DataFrame(rows)
    yr.to_csv(RES / "exante_multiyear.csv", index=False, float_format="%.4f")
    yr_rec = recovery(yr, ["window", "hours", "expected_hours", "mean_price", "price_std"])
    yr_rec.to_csv(RES / "exante_multiyear_recovery.csv", index=False, float_format="%.4f")
    out["multiyear_oxy_full"] = yr_rec.set_index("window").round(4).to_dict(orient="index")
    (RES / "exante_meta.json").write_text(json.dumps({"attribution": ATTRIBUTION, "capacity_factor": CF,
                                                      "storage_h": STORAGE_H, **out}, indent=2))
    plot_figure(yr_rec, st_rec)
    print(json.dumps(out, indent=1)[:3000])


if __name__ == "__main__":
    main()
