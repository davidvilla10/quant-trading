"""Fase 4 - Acto 2: evaluacion UNICA en el test sellado (2019-2026).
MA200 fija (ventana 200), mismos costes. No se ajusta nada despues de esto.
"""
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import yaml

from backtests.engine import run_backtest
from backtests.metrics import compute_metrics
from strategies.trend_ma import moving_average_filter
from strategies.smoke_strategies import buy_and_hold
from qtio import load_prices

ROOT = Path(__file__).resolve().parent
REPORTS = ROOT / "reports"
cfg = yaml.safe_load((ROOT / "config" / "backtest.yaml").read_text(encoding="utf-8"))
uni = yaml.safe_load((ROOT / "config" / "universe.yaml").read_text(encoding="utf-8"))
TICKERS = uni["tickers"]
CAP = float(cfg["initial_capital"])
SLIP, COMM = float(cfg["slippage_bps"]), float(cfg["commission"])
TRs, TRe = cfg["train_start"], cfg["train_end"]
TEs, TEe = cfg["test_start"], cfg["test_end"]


def bt(bars, w, start, end):
    b = bars.loc[start:end, ["Open", "Close"]]
    res = run_backtest(b, w.loc[start:end], CAP, SLIP, COMM)
    return compute_metrics(res.equity, res.exposure_flag, res.trades, CAP), res


print(f"\n=== TEST {TEs} .. {TEe} | MA200 vs Buy&Hold (una sola pasada) ===\n")
print(f"{'ticker':6} {'BH_CAGR':>8} {'MA_CAGR':>8} {'BH_MaxDD':>9} {'MA_MaxDD':>9} "
      f"{'BH_Shrp':>8} {'MA_Shrp':>8} {'MA_expo':>8} {'MA_ops':>7}")
agg = {"bh_dd": [], "ma_dd": [], "bh_sh": [], "ma_sh": []}
for t in TICKERS:
    bars = load_prices(t); close = bars["Close"]
    wbh, w200 = buy_and_hold(close), moving_average_filter(close, 200)
    mb, _ = bt(bars, wbh, TEs, TEe)
    mm, _ = bt(bars, w200, TEs, TEe)
    agg["bh_dd"].append(mb["max_drawdown"]); agg["ma_dd"].append(mm["max_drawdown"])
    agg["bh_sh"].append(mb["sharpe"]); agg["ma_sh"].append(mm["sharpe"])
    print(f"{t:6} {mb['CAGR']*100:>7.1f}% {mm['CAGR']*100:>7.1f}% "
          f"{mb['max_drawdown']*100:>8.1f}% {mm['max_drawdown']*100:>8.1f}% "
          f"{mb['sharpe']:>8.2f} {mm['sharpe']:>8.2f} {mm['exposicion']*100:>7.0f}% {mm['n_operaciones']:>7}")

import numpy as np
print(f"\nMedias TEST:  MaxDD  BH {np.mean(agg['bh_dd'])*100:5.1f}%  MA200 {np.mean(agg['ma_dd'])*100:5.1f}%"
      f"   |  Sharpe  BH {np.mean(agg['bh_sh']):.2f}  MA200 {np.mean(agg['ma_sh']):.2f}")

# ---- SPY: regimenes dentro del test (crisis nunca vistas) ----
print("\n=== SPY - regimenes en TEST: MA200 vs Buy&Hold (CAGR% | MaxDD%) ===")
spy = load_prices("SPY"); wbh = buy_and_hold(spy["Close"]); w200 = moving_average_filter(spy["Close"], 200)
regs = {"2020 COVID (ene-jun)": ("2020-01-01", "2020-06-30"),
        "2022 oso           ": ("2022-01-01", "2022-12-31"),
        "test completo      ": (TEs, TEe)}
for name, (a, b) in regs.items():
    mb, _ = bt(spy, wbh, a, b); mm, _ = bt(spy, w200, a, b)
    print(f"  {name}:  BH {mb['CAGR']*100:7.1f}|{mb['max_drawdown']*100:6.1f}   "
          f"MA200 {mm['CAGR']*100:7.1f}|{mm['max_drawdown']*100:6.1f}")

# ---- Grafico: SPY curva de capital en test ----
_, rb = bt(spy, wbh, TEs, TEe)
_, rm = bt(spy, w200, TEs, TEe)
fig, ax = plt.subplots(figsize=(11, 6))
ax.plot(rb.equity.index, rb.equity, label="Buy&Hold", lw=1.1)
ax.plot(rm.equity.index, rm.equity, label="MA200", lw=1.1)
ax.set_title("SPY - TEST out-of-sample 2019-2026 (capital 10.000, escala log)")
ax.set_ylabel("Capital (log)"); ax.set_yscale("log"); ax.legend(); ax.grid(True, which="both", alpha=0.3)
fig.tight_layout(); out = REPORTS / "test_spy.png"; fig.savefig(out, dpi=120)
print(f"\nGrafico -> {out}")
