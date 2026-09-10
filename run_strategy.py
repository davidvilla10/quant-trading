"""Fase 3: backtest de MA200 vs Buy&Hold en cada ETF, SOLO en el periodo train.
El periodo de test queda sellado hasta la Fase 4.
"""
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
import yaml

from backtests.engine import run_backtest
from backtests.metrics import compute_metrics
from strategies.smoke_strategies import buy_and_hold
from strategies.trend_ma import moving_average_filter
from qtio import load_prices

ROOT = Path(__file__).resolve().parent
REPORTS = ROOT / "reports"


def main():
    cfg = yaml.safe_load((ROOT / "config" / "backtest.yaml").read_text(encoding="utf-8"))
    uni = yaml.safe_load((ROOT / "config" / "universe.yaml").read_text(encoding="utf-8"))
    tickers = uni["tickers"]
    cap = float(cfg["initial_capital"])
    ts, te = cfg["train_start"], cfg["train_end"]

    rows = []
    for t in tickers:
        bars = load_prices(t)
        close = bars["Close"]
        signals = {"BuyHold": buy_and_hold(close), "MA200": moving_average_filter(close, 200)}
        rec = {"ticker": t}
        for name, w in signals.items():
            b = bars.loc[ts:te, ["Open", "Close"]]
            res = run_backtest(b, w.loc[ts:te], initial_capital=cap,
                               slippage_bps=float(cfg["slippage_bps"]),
                               commission=float(cfg["commission"]))
            m = compute_metrics(res.equity, res.exposure_flag, res.trades, cap)
            rec[f"{name}_CAGR"] = m["CAGR"]
            rec[f"{name}_MaxDD"] = m["max_drawdown"]
            rec[f"{name}_Sharpe"] = m["sharpe"]
            if name == "MA200":
                rec["MA200_expo"] = m["exposicion"]
                rec["MA200_ops"] = m["n_operaciones"]
        rows.append(rec)

    df = pd.DataFrame(rows).set_index("ticker")
    pd.set_option("display.width", 200)
    print(f"\n=== TRAIN {ts} .. {te} | MA200 vs Buy&Hold ===\n")
    show = df[["BuyHold_CAGR", "MA200_CAGR", "BuyHold_MaxDD", "MA200_MaxDD",
               "BuyHold_Sharpe", "MA200_Sharpe", "MA200_expo", "MA200_ops"]].copy()
    for c in show.columns:
        if c.endswith(("CAGR", "MaxDD", "expo")):
            show[c] = (show[c] * 100).round(1)
        elif c.endswith("Sharpe"):
            show[c] = show[c].round(2)
    print(show.to_string())
    print("\nMedias:  BuyHold MaxDD = {:.1f}%   MA200 MaxDD = {:.1f}%".format(
        df["BuyHold_MaxDD"].mean() * 100, df["MA200_MaxDD"].mean() * 100))

    # Grafico comparativo: CAGR y MaxDD por activo
    fig, (a1, a2) = plt.subplots(1, 2, figsize=(13, 5))
    x = np.arange(len(tickers)); wdt = 0.38
    a1.bar(x - wdt/2, df["BuyHold_CAGR"] * 100, wdt, label="Buy&Hold")
    a1.bar(x + wdt/2, df["MA200_CAGR"] * 100, wdt, label="MA200")
    a1.set_title("CAGR por activo (train)"); a1.set_ylabel("%"); a1.axhline(0, color="k", lw=0.6)
    a1.set_xticks(x); a1.set_xticklabels(tickers); a1.legend(); a1.grid(True, axis="y", alpha=0.3)
    a2.bar(x - wdt/2, df["BuyHold_MaxDD"] * 100, wdt, label="Buy&Hold")
    a2.bar(x + wdt/2, df["MA200_MaxDD"] * 100, wdt, label="MA200")
    a2.set_title("Max Drawdown por activo (train)"); a2.set_ylabel("%")
    a2.set_xticks(x); a2.set_xticklabels(tickers); a2.legend(); a2.grid(True, axis="y", alpha=0.3)
    fig.tight_layout()
    out = REPORTS / "strategy_train.png"
    fig.savefig(out, dpi=120)
    print(f"\nGrafico -> {out}")


if __name__ == "__main__":
    main()
