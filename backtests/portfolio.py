"""Backtester de CARTERA multi-activo con Risk Engine integrado.

Cada dia: senal (p. ej. MA200) -> peso objetivo por activo -> el Risk Engine
recorta cada COMPRA segun los limites de dimensionamiento -> ejecucion en la
apertura de T+1 con costes. Solo se opera cuando el peso objetivo de un activo
cambia (entradas/salidas de tendencia), lo que mantiene bajo el turnover.

El kill switch NO se activa aqui (es la capa de seguridad en vivo, Fase 8+); en
la simulacion historica aplicamos solo los limites de dimensionamiento.
"""
from __future__ import annotations

from dataclasses import dataclass

import numpy as np
import pandas as pd

from risk.engine import Order, PortfolioState


@dataclass
class PortfolioResult:
    equity: pd.Series
    gross_exposure: pd.Series
    turnover_annual: float
    params: dict


def run_portfolio(bars, signals, base_weight, risk_engine,
                  initial_capital: float = 10_000.0, slippage_bps: float = 2.0,
                  commission: float = 0.35, start=None, end=None) -> PortfolioResult:
    symbols = list(bars)
    idx = None
    for s in symbols:
        idx = bars[s].index if idx is None else idx.intersection(bars[s].index)
    idx = idx.sort_values()
    if start is not None:
        idx = idx[idx >= pd.Timestamp(start)]
    if end is not None:
        idx = idx[idx <= pd.Timestamp(end)]

    O = {s: bars[s]["Open"].reindex(idx).to_numpy(float) for s in symbols}
    C = {s: bars[s]["Close"].reindex(idx).to_numpy(float) for s in symbols}
    W = {s: signals[s].reindex(idx).shift(1).fillna(0.0).to_numpy(float) for s in symbols}

    slip = slippage_bps / 1e4
    cash = float(initial_capital)
    shares = {s: 0.0 for s in symbols}
    last_w = {s: 0.0 for s in symbols}
    eq_arr = np.empty(len(idx))
    expo_arr = np.empty(len(idx))
    traded = 0.0

    for i in range(len(idx)):
        o = {s: O[s][i] for s in symbols}
        c = {s: C[s][i] for s in symbols}
        eq_open = cash + sum(shares[s] * o[s] for s in symbols)

        desired = {s: base_weight * W[s][i] for s in symbols}
        ps = PortfolioState(equity=eq_open, cash=cash, positions=dict(shares),
                            prices=dict(o), peak_equity=eq_open,
                            day_start_equity=eq_open, week_start_equity=eq_open)

        acts = [(s, desired[s] * eq_open / o[s] - shares[s]) for s in symbols
                if abs(desired[s] - last_w[s]) > 1e-12 and o[s] > 0]

        for s, delta in acts:            # ventas primero (liberan caja, reducen riesgo)
            if delta < -1e-9:
                d = risk_engine.check_order(Order(s, "SELL", -delta, o[s]), ps)
                q = d.approved_quantity if d.approved else 0.0
                if q > 1e-9:
                    cash += q * o[s] * (1 - slip) - commission
                    shares[s] -= q
                    traded += q * o[s]
                    ps.positions[s] = shares[s]
                    ps.cash = cash

        for s, delta in acts:            # compras despues (el Risk Engine las recorta)
            if delta > 1e-9:
                d = risk_engine.check_order(Order(s, "BUY", delta, o[s]), ps)
                q = d.approved_quantity if d.approved else 0.0
                if q > 1e-9:
                    cash -= q * o[s] * (1 + slip) + commission
                    shares[s] += q
                    traded += q * o[s]
                    ps.positions[s] = shares[s]
                    ps.cash = cash

        for s in symbols:
            last_w[s] = desired[s]

        eq_c = cash + sum(shares[s] * c[s] for s in symbols)
        eq_arr[i] = eq_c
        invested = sum(shares[s] * c[s] for s in symbols)
        expo_arr[i] = invested / eq_c if eq_c > 0 else 0.0

    equity = pd.Series(eq_arr, index=idx, name="equity")
    years = (idx[-1] - idx[0]).days / 365.25
    turnover = traded / (equity.mean() * years) if years > 0 else float("nan")
    return PortfolioResult(equity, pd.Series(expo_arr, index=idx, name="gross"),
                           float(turnover), {"base_weight": base_weight})
