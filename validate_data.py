"""Validacion visual de los datos: precios ajustados normalizados (base 100).
Genera reports/validation_prices.png. No versionado (reports/*.png en .gitignore).
"""
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import pandas as pd
import yaml

ROOT = Path(__file__).resolve().parent
RAW = ROOT / "data" / "raw"
REPORTS = ROOT / "reports"


def main():
    tickers = yaml.safe_load((ROOT / "config" / "universe.yaml").read_text(encoding="utf-8"))["tickers"]
    fig, ax = plt.subplots(figsize=(11, 6))
    for t in tickers:
        s = pd.read_csv(RAW / f"{t}.csv", parse_dates=["Date"], index_col="Date")["Close"]
        ax.plot(s.index, s / s.iloc[0] * 100.0, label=t, linewidth=1.0)
    ax.set_title("ETFs USA - precio ajustado, base 100 (inicio = 100)")
    ax.set_ylabel("Indice (base 100, escala log)")
    ax.set_yscale("log")
    ax.legend(ncol=3)
    ax.grid(True, which="both", alpha=0.3)
    REPORTS.mkdir(parents=True, exist_ok=True)
    out = REPORTS / "validation_prices.png"
    fig.tight_layout()
    fig.savefig(out, dpi=120)
    print(f"Grafico guardado en {out}")


if __name__ == "__main__":
    main()
