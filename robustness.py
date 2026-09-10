"""Fase 4 - Acto 1: pruebas de robustez de MA200 SOLO en train.
El periodo de test permanece sellado (no se usa aqui).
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
TS, TE = cfg["train_start"], cfg["train_end"]


def bt(bars, w, start=TS, end=TE, slip=SLIP, comm=COMM):
    b = bars.loc[start:end, ["Open", "Close"]]
    res = run_backtest(b, w.loc[start:end], CAP, slip, comm)
    return compute_metrics(res.equity, res.exposure_flag, res.trades, CAP), res


# ---- 1) Sensibilidad al parametro (ventana) sobre los 6 activos ----
print("\n=== 1) SENSIBILIDAD A LA VENTANA (Sharpe | MaxDD%) en train ===")
windows = [100, 150, 200, 250]
sharpe_tbl = {}
print(f"{'ticker':6} " + " ".join(f"w{w:>3}".rjust(14) for w in windows))
for t in TICKERS:
    bars = load_prices(t); close = bars["Close"]
    cells, sh = [], []
    for w in windows:
        m, _ = bt(bars, moving_average_filter(close, w))
        cells.append(f"{m['sharpe']:.2f}|{m['max_drawdown']*100:5.1f}")
        sh.append(m["sharpe"])
    sharpe_tbl[t] = sh
    print(f"{t:6} " + " ".join(c.rjust(14) for c in cells))

# ---- 2) Estres de costes/slippage (SPY, ventana 200) ----
print("\n=== 2) ESTRES DE COSTES (SPY, MA200) ===")
spy = load_prices("SPY"); wspy = moving_average_filter(spy["Close"], 200)
print(f"{'slippage_bps':>12} {'CAGR%':>8} {'Sharpe':>8} {'MaxDD%':>8} {'ops':>5}")
for slip in [2, 5, 10, 20, 40]:
    m, _ = bt(spy, wspy, slip=slip)
    print(f"{slip:>12} {m['CAGR']*100:>8.2f} {m['sharpe']:>8.2f} {m['max_drawdown']*100:>8.1f} {m['n_operaciones']:>5}")

# ---- 3) Retraso de ejecucion (SPY): T+1 (base) vs T+2 ----
print("\n=== 3) RETRASO DE EJECUCION (SPY, MA200) ===")
for name, w in {"T+1 (base)": wspy, "T+2 (retraso extra)": wspy.shift(1)}.items():
    m, _ = bt(spy, w)
    print(f"  {name:20} CAGR {m['CAGR']*100:6.2f}%  Sharpe {m['sharpe']:.2f}  MaxDD {m['max_drawdown']*100:6.1f}%")

# ---- 4) Quitar las mejores operaciones (SPY) ----
print("\n=== 4) DEPENDENCIA DE LAS MEJORES OPERACIONES (SPY, MA200) ===")
_, res = bt(spy, wspy)
rets = sorted([tr["ret"] for tr in res.trades], reverse=True)
full = float(np.prod([1 + r for r in rets]) - 1)
print(f"  Operaciones totales: {len(rets)} | retorno total compuesto: {full*100:+.1f}%")
for k in [1, 3, 5]:
    rest = float(np.prod([1 + r for r in rets[k:]]) - 1)
    print(f"  Quitando las {k} mejores: {rest*100:+.1f}%  (top{k} aporta {(full-rest)*100:+.1f} pp)")

# ---- 5) Comportamiento por regimenes (SPY): MA200 vs Buy&Hold ----
print("\n=== 5) REGIMENES (SPY): MA200 vs Buy&Hold  (CAGR% | MaxDD%) ===")
regimes = {
    "2005-2007 previo": ("2005-01-01", "2007-12-31"),
    "2008 crash      ": ("2008-01-01", "2008-12-31"),
    "2009-2018 alcista": ("2009-01-01", "2018-12-31"),
}
wbh = buy_and_hold(spy["Close"])
for name, (a, b) in regimes.items():
    mb, _ = bt(spy, wbh, start=a, end=b)
    mm, _ = bt(spy, wspy, start=a, end=b)
    print(f"  {name}:  BH {mb['CAGR']*100:6.1f}|{mb['max_drawdown']*100:6.1f}   "
          f"MA200 {mm['CAGR']*100:6.1f}|{mm['max_drawdown']*100:6.1f}")

# ---- Grafico: estabilidad del Sharpe frente a la ventana ----
fig, ax = plt.subplots(figsize=(9, 5))
for t in TICKERS:
    ax.plot(windows, sharpe_tbl[t], marker="o", label=t)
ax.axvline(200, color="k", ls="--", lw=0.8, label="200 (elegido a priori)")
ax.set_title("Estabilidad del Sharpe frente a la ventana de la media (train)")
ax.set_xlabel("Ventana (dias)"); ax.set_ylabel("Sharpe"); ax.grid(True, alpha=0.3); ax.legend(ncol=3)
fig.tight_layout(); out = REPORTS / "robustness_window.png"; fig.savefig(out, dpi=120)
print(f"\nGrafico -> {out}")
