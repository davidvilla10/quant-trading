"""Tests del backtester de cartera."""
import numpy as np
import pandas as pd
import pytest

from backtests.portfolio import run_portfolio
from risk.engine import RiskEngine

CFG = {
    "max_risk_per_trade_pct": 2.0, "max_position_pct": 20.0, "max_total_exposure_pct": 100.0,
    "max_sector_exposure_pct": 40.0, "max_positions": 4, "max_daily_loss_pct": 3.0,
    "max_weekly_loss_pct": 6.0, "max_drawdown_pct": 20.0,
    "allowed_symbols": ["SPY", "QQQ", "IWM", "XLK"],
    "sectors": {"SPY": "equity_broad", "QQQ": "equity_tech", "IWM": "equity_small", "XLK": "equity_tech"},
}


def _bars(prices):
    idx = pd.bdate_range("2020-01-01", periods=len(prices))
    df = pd.DataFrame({"Open": prices, "Close": prices}, index=idx)
    return df


def test_sin_senal_equity_plana():
    bars = {"SPY": _bars([100.0] * 50)}
    sig = {"SPY": pd.Series(0.0, index=bars["SPY"].index)}
    res = run_portfolio(bars, sig, 1.0, RiskEngine(CFG), 10_000, 0, 0)
    assert np.allclose(res.equity.to_numpy(), 10_000.0)


def test_limite_posicion_recorta_exposicion():
    # base_weight 1.0 querria 100% en SPY, pero el limite de posicion (20%) manda
    bars = {"SPY": _bars([100.0] * 50)}
    sig = {"SPY": pd.Series(1.0, index=bars["SPY"].index)}
    res = run_portfolio(bars, sig, 1.0, RiskEngine(CFG), 10_000, 0, 0)
    assert res.gross_exposure.iloc[-1] == pytest.approx(0.20, abs=0.01)


def test_determinismo():
    p = list(100 + np.cumsum(np.sin(np.arange(200) / 5.0)))
    bars = {"SPY": _bars(p), "QQQ": _bars([x * 1.1 for x in p])}
    sig = {"SPY": pd.Series((pd.Series(p) > 100).astype(float).values, index=bars["SPY"].index),
           "QQQ": pd.Series(1.0, index=bars["QQQ"].index)}
    r1 = run_portfolio(bars, sig, 0.25, RiskEngine(CFG), 10_000, 2, 0.35)
    r2 = run_portfolio(bars, sig, 0.25, RiskEngine(CFG), 10_000, 2, 0.35)
    assert np.array_equal(r1.equity.to_numpy(), r2.equity.to_numpy())
