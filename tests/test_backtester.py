"""Tests del backtester: determinismo, convencion T+1, efecto de costes."""
import numpy as np
import pandas as pd
import pytest

from backtests.engine import run_backtest
from backtests.metrics import compute_metrics
from strategies.smoke_strategies import sma_crossover


def _bars(prices):
    idx = pd.bdate_range("2020-01-01", periods=len(prices))
    return pd.DataFrame({"Open": prices, "Close": prices}, index=idx)


def test_flat_equity_sin_posicion():
    bars = _bars([100, 101, 102, 103, 104])
    w = pd.Series(0.0, index=bars.index)
    res = run_backtest(bars, w, initial_capital=10_000, slippage_bps=2, commission=0.35)
    assert np.allclose(res.equity.to_numpy(), 10_000.0)
    assert res.trades == []


def test_buy_and_hold_entra_en_T1_sin_costes():
    prices = [100, 110, 121, 133.1]  # +10% cada dia
    bars = _bars(prices)
    w = pd.Series(1.0, index=bars.index)
    res = run_backtest(bars, w, initial_capital=10_000, slippage_bps=0, commission=0)
    # Convencion: se compra en la APERTURA de T+1 (indice 1 = precio 110).
    esperado = 10_000 * prices[-1] / prices[1]
    assert res.equity.iloc[-1] == pytest.approx(esperado, rel=1e-9)


def test_determinismo():
    prices = list(100 + np.cumsum(np.sin(np.arange(300) / 5.0)))
    bars = _bars(prices)
    w = sma_crossover(pd.Series(prices, index=bars.index), 5, 20)
    r1 = run_backtest(bars, w).equity.to_numpy()
    r2 = run_backtest(bars, w).equity.to_numpy()
    assert np.array_equal(r1, r2)


def test_costes_reducen_capital():
    prices = list(100 + np.cumsum(np.sin(np.arange(400) / 5.0)))
    bars = _bars(prices)
    w = sma_crossover(pd.Series(prices, index=bars.index), 5, 20)
    sin = run_backtest(bars, w, slippage_bps=0, commission=0).equity.iloc[-1]
    con = run_backtest(bars, w, slippage_bps=5, commission=1.0).equity.iloc[-1]
    assert con < sin  # con turnover, los costes restan


def test_maxdd_no_positivo():
    prices = [100, 90, 80, 120, 60]
    bars = _bars(prices)
    w = pd.Series(1.0, index=bars.index)
    res = run_backtest(bars, w)
    m = compute_metrics(res.equity, res.exposure_flag, res.trades, 10_000)
    assert m["max_drawdown"] <= 0.0
