"""Backtest CANONICO = el bucle en vivo (run_cycle) replayado dia a dia.

Usa EXACTAMENTE la logica que correra en produccion (banda de rebalanceo + comision
+ slippage + Risk Engine), con señal de ayer y ejecucion hoy (sin look-ahead).
Reporta metricas netas de costes por periodo (train/test). Esta es la expectativa
REAL de la cartera C; el backtest de la Fase 6 (run_portfolio) queda como contraste.
"""
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import pandas as pd
import yaml

from execution.broker import SimulatedBroker
from risk.engine import RiskEngine
from observability.logbook import LogBook
from live.daily_cycle import run_cycle
from strategies.trend_ma import moving_average_filter
from qtio import load_prices

ROOT = Path(__file__).resolve().parent
REPORTS = ROOT / "reports"
cfg = yaml.safe_load((ROOT / "config" / "backtest.yaml").read_text(encoding="utf-8"))
RV = ["SPY", "QQQ", "IWM", "XLK"]; DIV = ["TLT", "GLD"]; ALL6 = RV + DIV
CAP = float(cfg["initial_capital"]); SLIP = float(cfg["slippage_bps"])
COMM = float(cfg["commission"]); BAND = float(cfg.get("rebalance_band", 0.08))


def stats(s):
    r = s.pct_change().dropna()
    years = (s.index[-1] - s.index[0]).days / 365.25
    cagr = (s.iloc[-1] / s.iloc[0]) ** (1 / years) - 1 if years > 0 else float("nan")
    dd = (s / s.cummax() - 1).min()
    sharpe = (r.mean() * 252) / (r.std(ddof=0) * (252 ** 0.5)) if r.std() else float("nan")
    return cagr, dd, sharpe


def main():
    bars = {s: load_prices(s) for s in ALL6}
    sig = {s: (moving_average_filter(bars[s]["Close"], 200) if s in RV
               else pd.Series(1.0, index=bars[s].index)).shift(1).fillna(0.0) for s in ALL6}
    idx = None
    for s in ALL6:
        idx = bars[s].index if idx is None else idx.intersection(bars[s].index)
    idx = idx.sort_values(); idx = idx[idx >= pd.Timestamp("2006-01-01")]

    broker = SimulatedBroker({s: float(bars[s]["Close"].iloc[0]) for s in ALL6},
                             slippage_bps=SLIP, initial_cash=CAP, commission=COMM)
    risk = RiskEngine.from_yaml(ROOT / "config" / "risk.yaml")
    lb = LogBook(); peak = CAP; eq = []; fills = 0
    for d in idx:
        prices = {s: float(bars[s].loc[d, "Close"]) for s in ALL6}
        signals = {s: float(sig[s].loc[d]) for s in ALL6}
        res, equity, peak, _ = run_cycle(broker, risk, lb, prices, signals, 1/6, peak, rebalance_band=BAND)
        fills += sum(1 for _, r in res if r and getattr(r, "status", None) and r.status.status == "FILLED")
        eq.append(equity)
    live = pd.Series(eq, index=idx)

    print(f"CARTERA C en vivo (banda {BAND:.0%}, comision {COMM}, slippage {SLIP}pb)")
    print(f"Periodo {idx[0].date()}..{idx[-1].date()} | operaciones totales {fills} "
          f"(~{fills/((idx[-1]-idx[0]).days/365.25):.0f}/año) | comisiones pagadas ~{fills*COMM:,.0f}\n")
    print(f"{'periodo':18} {'CAGR':>8} {'MaxDD':>8} {'Sharpe':>7}")
    for name, a, b in [("TRAIN 2006-2018", "2006-01-01", "2018-12-31"),
                       ("TEST 2019-2026", "2019-01-01", "2026-12-31"),
                       ("COMPLETO", str(idx[0].date()), str(idx[-1].date()))]:
        sub = live.loc[a:b]
        c, dd, sh = stats(sub)
        print(f"{name:18} {c:+8.2%} {dd:8.2%} {sh:7.2f}")

    fig, ax = plt.subplots(figsize=(11, 6))
    ax.plot(live.index, live, lw=1.1, label="Cartera C en vivo (neto de costes)")
    ax.axvspan(pd.Timestamp("2019-01-01"), live.index[-1], alpha=0.06, color="green")
    ax.set_yscale("log"); ax.set_ylabel("Equity (log)"); ax.grid(True, which="both", alpha=0.3); ax.legend()
    ax.set_title(f"Cartera C - backtest canonico (bucle en vivo, banda {BAND:.0%}, neto)")
    REPORTS.mkdir(parents=True, exist_ok=True)
    out = REPORTS / "cartera_c_live.png"
    fig.tight_layout(); fig.savefig(out, dpi=120)
    print(f"\nGrafico -> {out}")


if __name__ == "__main__":
    main()
