"""Tests del ciclo diario (contra broker simulado)."""
import numpy as np

from execution.broker import SimulatedBroker
from observability.logbook import LogBook
from live.daily_cycle import run_cycle
from risk.engine import RiskEngine

CFG = {
    "max_risk_per_trade_pct": 2.0, "max_position_pct": 20.0, "max_total_exposure_pct": 100.0,
    "max_sector_exposure_pct": 40.0, "max_positions": 4, "max_daily_loss_pct": 3.0,
    "max_weekly_loss_pct": 6.0, "max_drawdown_pct": 20.0,
    "allowed_symbols": ["SPY", "QQQ"], "sectors": {"SPY": "a", "QQQ": "b"},
}
PRICES = {"SPY": 100.0, "QQQ": 100.0}


def test_compra_solo_lo_que_tiene_senal():
    b = SimulatedBroker(PRICES, slippage_bps=0, initial_cash=10_000)
    lb = LogBook()
    run_cycle(b, RiskEngine(CFG), lb, PRICES, {"SPY": 1.0, "QQQ": 0.0}, 0.5, 10_000)
    assert b.get_positions().get("SPY", 0) > 0        # SPY con señal -> comprado
    assert b.get_positions().get("QQQ", 0) == 0        # QQQ sin señal -> nada


def test_cap_posicion_limita():
    # base 1.0 querria 100% en SPY; el cap de posicion (20%) manda
    b = SimulatedBroker({"SPY": 100.0}, slippage_bps=0, initial_cash=10_000)
    run_cycle(b, RiskEngine(CFG), LogBook(), {"SPY": 100.0}, {"SPY": 1.0}, 1.0, 10_000)
    invested = b.get_positions()["SPY"] * 100.0
    assert invested == 10_000 * 0.20 or abs(invested - 2000) < 50


def test_determinismo():
    r = []
    for _ in range(2):
        b = SimulatedBroker(PRICES, slippage_bps=2, initial_cash=10_000)
        run_cycle(b, RiskEngine(CFG), LogBook(), PRICES, {"SPY": 1.0, "QQQ": 1.0}, 0.5, 10_000)
        r.append(b.get_positions().get("SPY", 0))
    assert r[0] == r[1]
