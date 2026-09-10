"""Fase 6: comparativa de carteras sobre el universo de 6 ETFs.
  A) Equal-weight Buy&Hold pasivo (6 activos)
  B) Tendencia (MA200) solo en el sleeve de RV (SPY/QQQ/IWM/XLK)
  C) Tendencia en RV + TLT/GLD como diversificadores buy&hold
Todo pasa por el Risk Engine (limites de dimensionamiento). Sin ajustar parametros.
"""
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
import yaml

from backtests.portfolio import run_portfolio
from backtests.metrics import compute_metrics
from strategies.trend_ma import moving_average_filter
from risk.engine import RiskEngine
from qtio import load_prices

ROOT = Path(__file__).resolve().parent
REPORTS = ROOT / "reports"
cfg = yaml.safe_load((ROOT / "config" / "backtest.yaml").read_text(encoding="utf-8"))
RV = ["SPY", "QQQ", "IWM", "XLK"]
DIV = ["TLT", "GLD"]
ALL6 = RV + DIV
CAP = float(cfg["initial_capital"]); SLIP = float(cfg["slippage_bps"]); COMM = float(cfg["commission"])
TRs, TRe, TEs, TEe = cfg["train_start"], cfg["train_end"], cfg["test_start"], cfg["test_end"]


def line(name, m, extra=""):
    print(f"  {name:26} CAGR {m['CAGR']*100:6.2f}%  Vol {m['volatilidad_anual']*100:5.1f}%  "
          f"Sharpe {m['sharpe']:.2f}  MaxDD {m['max_drawdown']*100:6.1f}%  {extra}")


def main():
    bars = {s: load_prices(s) for s in ALL6}
    risk = RiskEngine.from_yaml(ROOT / "config" / "risk.yaml")

    # B) tendencia solo RV
    sig_rv = {s: moving_average_filter(bars[s]["Close"], 200) for s in RV}
    resB = run_portfolio({s: bars[s] for s in RV}, sig_rv, 1.0 / len(RV), risk, CAP, SLIP, COMM)
    mB = compute_metrics(resB.equity, resB.gross_exposure, [], CAP)

    # C) tendencia RV + diversificadores buy&hold (TLT/GLD siempre dentro)
    sig_all = {s: moving_average_filter(bars[s]["Close"], 200) for s in RV}
    for s in DIV:
        sig_all[s] = pd.Series(1.0, index=bars[s].index)
    resC = run_portfolio(bars, sig_all, 1.0 / len(ALL6), risk, CAP, SLIP, COMM)
    mC = compute_metrics(resC.equity, resC.gross_exposure, [], CAP)

    # A) benchmark: equal-weight buy&hold de los 6
    idx = resC.equity.index
    normA = sum(bars[s]["Close"].reindex(idx) / bars[s]["Close"].reindex(idx).iloc[0] for s in ALL6) / len(ALL6)
    benchA = (CAP * normA).rename("bench")
    mA = compute_metrics(benchA, pd.Series(1.0, index=idx), [], CAP)

    print(f"\n=== CARTERAS {idx[0].date()} .. {idx[-1].date()} ===")
    line("A) Buy&Hold pasivo (6)", mA)
    line("B) Tendencia RV (4)", mB, f"expo {resB.gross_exposure.mean()*100:3.0f}%  turn {resB.turnover_annual:.2f}x")
    line("C) Tendencia RV + TLT/GLD", mC, f"expo {resC.gross_exposure.mean()*100:3.0f}%  turn {resC.turnover_annual:.2f}x")

    print("\n  C) sub-periodos:")
    for lab, (a, b) in {"train 2005-2018": (TRs, TRe), "test 2019-2026": (TEs, TEe)}.items():
        sub = resC.equity.loc[a:b]
        ms = compute_metrics(sub, resC.gross_exposure.loc[a:b], [], sub.iloc[0])
        line("   " + lab, ms)

    print("\n  Correlacion diaria (6 activos):")
    rets = pd.DataFrame({s: bars[s]["Close"].reindex(idx).pct_change() for s in ALL6}).dropna()
    print(rets.corr().round(2).to_string())

    fig, (a1, a2) = plt.subplots(2, 1, figsize=(11, 8), sharex=True, gridspec_kw={"height_ratios": [3, 1]})
    a1.plot(benchA.index, benchA, label="A) Buy&Hold pasivo", lw=1.0, alpha=0.8)
    a1.plot(resB.equity.index, resB.equity, label="B) Tendencia RV", lw=1.1)
    a1.plot(resC.equity.index, resC.equity, label="C) Tendencia RV + TLT/GLD", lw=1.3)
    a1.set_yscale("log"); a1.set_ylabel("Capital (log)"); a1.legend(); a1.grid(True, which="both", alpha=0.3)
    a1.set_title("Carteras: pasiva vs tendencia vs tendencia+diversificadores")
    for res, lab in [(resB, "B) Tendencia RV"), (resC, "C) +Diversificadores")]:
        dd = res.equity / res.equity.cummax() - 1.0
        a2.plot(dd.index, dd * 100, lw=0.9, label=lab)
    a2.set_ylabel("Drawdown %"); a2.legend(); a2.grid(True, alpha=0.3)
    fig.tight_layout()
    out = REPORTS / "portfolio.png"
    fig.savefig(out, dpi=120)
    print(f"\nGrafico -> {out}")


if __name__ == "__main__":
    main()
