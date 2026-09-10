"""Backtester propio, transparente y determinista (long-only, un activo).

Convencion de ejecucion (anti look-ahead): la senal se decide con el CIERRE del
dia T y se EJECUTA en la APERTURA del dia T+1. El motor aplica ese desplazamiento
internamente (shift de 1), de modo que una estrategia no puede ver el futuro.

Costes: slippage en pb sobre el precio de ejecucion (compra mas cara, venta mas
barata) + comision fija por operacion.
"""
from __future__ import annotations

from dataclasses import dataclass, field

import numpy as np
import pandas as pd


@dataclass
class BacktestResult:
    equity: pd.Series          # curva de capital (marcada a cierre)
    exposure_flag: pd.Series   # True los dias con posicion > 0
    trades: list               # operaciones (round-trips de exposicion)
    params: dict = field(default_factory=dict)


def run_backtest(bars: pd.DataFrame, target_weight: pd.Series,
                 initial_capital: float = 10_000.0, slippage_bps: float = 2.0,
                 commission: float = 0.35) -> BacktestResult:
    if not {"Open", "Close"}.issubset(bars.columns):
        raise ValueError("bars debe tener columnas 'Open' y 'Close'")

    dates = bars.index
    opens = bars["Open"].to_numpy(dtype=float)
    closes = bars["Close"].to_numpy(dtype=float)

    # Anti look-ahead: decision en cierre de T -> ejecucion en apertura de T+1.
    w = (target_weight.reindex(dates).shift(1).fillna(0.0)
         .clip(lower=0.0, upper=1.0).to_numpy(dtype=float))

    slip = slippage_bps / 10_000.0
    cash = float(initial_capital)
    shares = 0.0

    equity = np.empty(len(dates))
    exposed = np.zeros(len(dates), dtype=bool)
    trades = []
    in_trade, entry_equity, entry_date = False, None, None

    for i in range(len(dates)):
        o, c = opens[i], closes[i]
        if o > 0:
            equity_open = cash + shares * o
            target_shares = (w[i] * equity_open) / o
            delta = target_shares - shares
            if abs(delta) > 1e-12:
                exec_price = o * (1 + slip) if delta > 0 else o * (1 - slip)
                cash -= delta * exec_price
                cash -= commission
                shares = target_shares
        eq = cash + shares * c
        equity[i] = eq
        is_exp = shares > 1e-9
        exposed[i] = is_exp
        if is_exp and not in_trade:
            in_trade, entry_equity, entry_date = True, (cash + shares * o), dates[i]
        elif not is_exp and in_trade:
            in_trade = False
            trades.append({"entry": entry_date, "exit": dates[i],
                           "ret": eq / entry_equity - 1.0, "pnl": eq - entry_equity})

    if in_trade:
        trades.append({"entry": entry_date, "exit": dates[-1],
                       "ret": equity[-1] / entry_equity - 1.0,
                       "pnl": equity[-1] - entry_equity})

    return BacktestResult(
        equity=pd.Series(equity, index=dates, name="equity"),
        exposure_flag=pd.Series(exposed, index=dates, name="exposed"),
        trades=trades,
        params={"initial_capital": initial_capital, "slippage_bps": slippage_bps,
                "commission": commission},
    )
