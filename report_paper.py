"""Fase 12: informe del paper trading simulado a partir de logs/track_record.csv.
Muestra la curva de equity acumulada y metricas, para comparar con el backtest.
"""
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import pandas as pd

ROOT = Path(__file__).resolve().parent
TRACK = ROOT / "logs" / "track_record.csv"
REPORTS = ROOT / "reports"


def main():
    if not TRACK.exists():
        print("Aun no hay track record. Ejecuta run_daily.py algunos dias primero.")
        return
    df = pd.read_csv(TRACK)
    if df.empty:
        print("Track record vacio.")
        return
    eq = df["equity"]
    cap = eq.iloc[0]
    total = eq.iloc[-1] / cap - 1.0
    maxdd = (eq / eq.cummax() - 1.0).min()
    print(f"Ciclos registrados: {len(df)}  ({df['asof'].iloc[0]} .. {df['asof'].iloc[-1]})")
    print(f"Equity: {cap:,.0f} -> {eq.iloc[-1]:,.0f}  ({total:+.2%})")
    print(f"Max drawdown (paper): {maxdd:.2%}")
    print(f"Dias con kill switch: {int(df['kill'].sum())}")
    print("Referencia backtest cartera C: Sharpe ~0,90 | MaxDD ~-15% | CAGR ~7%")

    fig, ax = plt.subplots(figsize=(10, 5))
    ax.plot(range(len(eq)), eq, marker=".")
    ax.set_title("Paper simulado - equity acumulada (cartera C)")
    ax.set_xlabel("ciclo diario"); ax.set_ylabel("equity"); ax.grid(True, alpha=0.3)
    REPORTS.mkdir(parents=True, exist_ok=True)
    out = REPORTS / "paper_report.png"
    fig.tight_layout(); fig.savefig(out, dpi=120)
    print(f"Grafico -> {out}")


if __name__ == "__main__":
    main()
