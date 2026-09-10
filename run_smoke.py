"""Smoke test del backtester sobre datos reales (SPY). NO es 'la estrategia'."""
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

from backtests.engine import run_backtest
from backtests.metrics import compute_metrics
from strategies.smoke_strategies import buy_and_hold, sma_crossover
from qtio import load_prices

ROOT = Path(__file__).resolve().parent
REPORTS = ROOT / "reports"


def show(name, m):
    wr = f"{m['win_rate']:.0%}" if m["n_operaciones"] else "n/a"
    print(f"\n=== {name} ===")
    print(f"  Capital: {m['capital_inicial']:.0f} -> {m['capital_final']:.0f} ({m['rentabilidad_total']:+.1%})")
    print(f"  CAGR {m['CAGR']:+.2%} | Vol {m['volatilidad_anual']:.2%} | Sharpe {m['sharpe']:.2f} | MaxDD {m['max_drawdown']:.2%}")
    print(f"  Exposicion {m['exposicion']:.0%} | Ops {m['n_operaciones']} | WinRate {wr} | PF {m['profit_factor']:.2f}")


def main():
    ticker = "SPY"
    bars = load_prices(ticker)
    close = bars["Close"]
    strategies = {"Buy&Hold": buy_and_hold(close),
                  "SMA 50/200": sma_crossover(close, 50, 200)}
    results = {}
    for name, w in strategies.items():
        res = run_backtest(bars[["Open", "Close"]], w, initial_capital=10_000.0,
                           slippage_bps=2.0, commission=0.35)
        m = compute_metrics(res.equity, res.exposure_flag, res.trades, 10_000.0)
        results[name] = res
        show(f"{ticker} - {name}", m)

    fig, ax = plt.subplots(figsize=(11, 6))
    for name, res in results.items():
        ax.plot(res.equity.index, res.equity, label=name, linewidth=1.0)
    ax.set_title(f"Backtester (smoke) - {ticker} - capital inicial 10.000")
    ax.set_ylabel("Capital (escala log)")
    ax.set_yscale("log")
    ax.legend()
    ax.grid(True, which="both", alpha=0.3)
    REPORTS.mkdir(parents=True, exist_ok=True)
    out = REPORTS / "backtest_smoke.png"
    fig.tight_layout()
    fig.savefig(out, dpi=120)
    print(f"\nGrafico -> {out}")


if __name__ == "__main__":
    main()
