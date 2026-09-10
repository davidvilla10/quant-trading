"""Fase 7: monitor de salud sobre la cartera C (tendencia RV + TLT/GLD).
Aprende la norma en train y marca cuando el comportamiento se sale de ella.
"""
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import pandas as pd
import yaml

from backtests.portfolio import run_portfolio
from strategies.trend_ma import moving_average_filter
from risk.engine import RiskEngine
from monitoring.health import HealthMonitor
from qtio import load_prices

ROOT = Path(__file__).resolve().parent
REPORTS = ROOT / "reports"
cfg = yaml.safe_load((ROOT / "config" / "backtest.yaml").read_text(encoding="utf-8"))
RV = ["SPY", "QQQ", "IWM", "XLK"]; DIV = ["TLT", "GLD"]; ALL6 = RV + DIV
CAP = float(cfg["initial_capital"]); SLIP = float(cfg["slippage_bps"]); COMM = float(cfg["commission"])
TRs, TRe, TEs, TEe = cfg["train_start"], cfg["train_end"], cfg["test_start"], cfg["test_end"]


def main():
    bars = {s: load_prices(s) for s in ALL6}
    sig = {s: moving_average_filter(bars[s]["Close"], 200) for s in RV}
    for s in DIV:
        sig[s] = pd.Series(1.0, index=bars[s].index)
    risk = RiskEngine.from_yaml(ROOT / "config" / "risk.yaml")
    eq = run_portfolio(bars, sig, 1.0 / len(ALL6), risk, CAP, SLIP, COMM).equity

    mon = HealthMonitor(window=63).fit(eq.loc[TRs:TRe])
    print("Norma aprendida (train):")
    for k, v in mon.ref.items():
        print(f"  {k:9} {v: .4f}")

    df = mon.evaluate(eq)
    test = df.loc[TEs:TEe]
    print(f"\nTEST 2019-2026: {int(test['alert'].sum())} dias con ALERTA COMPUESTA (accionable) y {int(test['any_alert'].sum())} con alguna senal suelta, de {len(test)} dias")
    for col, name in [("alert_dd", "drawdown>max"), ("alert_vol", "vol anomala"),
                      ("alert_uw", "underwater record"), ("alert_ret", "racha mala")]:
        print(f"  {name:18}: {int(test[col].sum())} dias")

    print("\nEstado a fecha final de la serie:")
    st = mon.status(eq)
    if not st:
        print("  OK - sin alertas (comportamiento dentro de la norma)")
    for a in st:
        print(f"  [{a.level}] {a.metric}: {a.value:.3f} (ref {a.reference:.3f}) - {a.message}")

    fig, ax = plt.subplots(figsize=(11, 5))
    ax.plot(eq.index, eq, lw=1.0, label="Cartera C")
    alert_idx = df.index[df["alert"].fillna(False)]
    ax.scatter(alert_idx, eq.reindex(alert_idx), s=6, color="tab:red", label="dia con alerta", zorder=3)
    ax.axvspan(pd.Timestamp(TEs), pd.Timestamp(TEe), alpha=0.06, color="green")
    ax.set_yscale("log"); ax.set_ylabel("Capital (log)"); ax.legend(); ax.grid(True, which="both", alpha=0.3)
    ax.set_title("Monitor de salud sobre la cartera C (norma aprendida en train)")
    fig.tight_layout(); out = REPORTS / "health_monitor.png"; fig.savefig(out, dpi=120)
    print(f"\nGrafico -> {out}")


if __name__ == "__main__":
    main()
