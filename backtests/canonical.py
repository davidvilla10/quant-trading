"""Fuente UNICA del backtest canonico = el bucle en vivo (run_cycle) replayado.

Tanto replay_daily.py (informe) como monitoring/live_health.py (norma del monitor
de salud) importan de aqui, para que NUNCA diverja la logica. Sin look-ahead:
la señal es la de ayer (.shift(1)); ejecucion con los precios de hoy.
"""
from __future__ import annotations

from pathlib import Path

import pandas as pd
import yaml

from execution.broker import SimulatedBroker
from risk.engine import RiskEngine
from observability.logbook import LogBook
from live.daily_cycle import run_cycle
from strategies.trend_ma import moving_average_filter
from qtio import load_prices

RV = ["SPY", "QQQ", "IWM", "XLK"]
DIV = ["TLT", "GLD"]
ALL6 = RV + DIV


def build_live_equity(root: Path, start: str = "2006-01-01", end: str | None = None):
    """Replaya el bucle en vivo dia a dia y devuelve (equity: pd.Series, n_fills, comision_pagada)."""
    cfg = yaml.safe_load((root / "config" / "backtest.yaml").read_text(encoding="utf-8"))
    cap = float(cfg["initial_capital"]); slip = float(cfg["slippage_bps"])
    band = float(cfg.get("rebalance_band", 0.08))
    cmin = float(cfg.get("commission_min", 0.0)); cbps = float(cfg.get("commission_bps", 0.0))

    bars = {s: load_prices(s) for s in ALL6}
    sig = {s: (moving_average_filter(bars[s]["Close"], 200) if s in RV
               else pd.Series(1.0, index=bars[s].index)).shift(1).fillna(0.0) for s in ALL6}
    idx = None
    for s in ALL6:
        idx = bars[s].index if idx is None else idx.intersection(bars[s].index)
    idx = idx.sort_values()
    idx = idx[idx >= pd.Timestamp(start)]
    if end is not None:
        idx = idx[idx <= pd.Timestamp(end)]

    broker = SimulatedBroker({s: float(bars[s]["Close"].iloc[0]) for s in ALL6},
                             slippage_bps=slip, initial_cash=cap,
                             commission_min=cmin, commission_bps=cbps)
    risk = RiskEngine.from_yaml(root / "config" / "risk.yaml")
    lb = LogBook(); peak = cap; eq = []; fills = 0
    for d in idx:
        prices = {s: float(bars[s].loc[d, "Close"]) for s in ALL6}
        signals = {s: float(sig[s].loc[d]) for s in ALL6}
        res, equity, peak, _ = run_cycle(broker, risk, lb, prices, signals, 1 / 6, peak,
                                         rebalance_band=band, cycle_tag=str(d.date()))
        fills += sum(1 for _, r in res if r and getattr(r, "sent", False)
                     and getattr(r, "status", None) and r.status.status in ("FILLED", "PARTIAL"))
        eq.append(equity)
    return pd.Series(eq, index=idx), fills, broker.commission_paid
