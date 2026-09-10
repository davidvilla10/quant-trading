"""Tests del Execution Engine, el broker simulado y el pipeline riesgo->ejecucion."""
import json

import pytest

from execution.broker import SimulatedBroker, BrokerOrder
from execution.engine import ExecutionEngine
from execution.pipeline import run_trade_pipeline
from observability.logbook import LogBook
from risk.engine import RiskEngine, PortfolioState

PRICES = {"SPY": 100.0, "QQQ": 100.0}
CFG = {
    "max_risk_per_trade_pct": 2.0, "max_position_pct": 20.0, "max_total_exposure_pct": 100.0,
    "max_sector_exposure_pct": 40.0, "max_positions": 4, "max_daily_loss_pct": 3.0,
    "max_weekly_loss_pct": 6.0, "max_drawdown_pct": 20.0,
    "allowed_symbols": ["SPY", "QQQ"], "sectors": {"SPY": "equity_broad", "QQQ": "equity_tech"},
}


def _ps(**kw):
    base = dict(equity=10_000.0, cash=10_000.0, positions={}, prices=dict(PRICES),
                peak_equity=10_000.0, day_start_equity=10_000.0, week_start_equity=10_000.0,
                pending_order_ids=set())
    base.update(kw)
    return PortfolioState(**base)


def test_broker_simulado_llena_y_actualiza_posicion():
    b = SimulatedBroker(PRICES)
    st = b.place_order(BrokerOrder("SPY", "BUY", 10, client_order_id="c1"))
    assert st.status == "FILLED" and st.filled_qty == 10
    assert b.get_positions()["SPY"] == 10


def test_engine_rechaza_si_desconectado():
    b = SimulatedBroker(PRICES, connected=False)
    e = ExecutionEngine(b)
    r = e.submit("c1", "SPY", "BUY", 10, 100)
    assert not r.sent and "desconectado" in r.note
    assert b.get_positions() == {}


def test_engine_no_reenvia_duplicado():
    b = SimulatedBroker(PRICES)
    e = ExecutionEngine(b)
    r1 = e.submit("c1", "SPY", "BUY", 10, 100)
    r2 = e.submit("c1", "SPY", "BUY", 10, 100)   # mismo id
    assert r1.sent and not r2.sent
    assert b.get_positions()["SPY"] == 10        # solo una vez


def test_engine_maneja_rechazo():
    b = SimulatedBroker(PRICES, reject_symbols=["SPY"])
    e = ExecutionEngine(b)
    r = e.submit("c1", "SPY", "BUY", 10, 100)
    assert r.sent and r.status.status == "REJECTED"
    assert b.get_positions().get("SPY", 0) == 0


def test_engine_maneja_parcial():
    b = SimulatedBroker(PRICES, partial_fill={"SPY": 0.5})
    e = ExecutionEngine(b)
    r = e.submit("c1", "SPY", "BUY", 10, 100)
    assert r.status.status == "PARTIAL" and r.status.filled_qty == 5


def test_pipeline_riesgo_rechaza_no_envia():
    b = SimulatedBroker(PRICES)
    e = ExecutionEngine(b)
    risk = RiskEngine(CFG)
    res = run_trade_pipeline([{"symbol": "NVDA", "side": "BUY", "quantity": 10, "price": 100}],
                             _ps(), risk, e)
    assert res[0][0] == "REJECTED_BY_RISK"
    assert b.get_positions() == {}               # nada llego al broker


def test_pipeline_riesgo_reduce_envia_recortado():
    b = SimulatedBroker(PRICES)
    e = ExecutionEngine(b)
    risk = RiskEngine(CFG)
    # pedir 30% en SPY -> el Risk Engine lo recorta a 20%
    res = run_trade_pipeline([{"symbol": "SPY", "side": "BUY", "quantity": 30, "price": 100}],
                             _ps(), risk, e)
    action, r = res[0]
    assert action == "REDUCE" and r.status.status == "FILLED"
    assert b.get_positions()["SPY"] == pytest.approx(20)


def test_logbook_escribe_jsonl(tmp_path):
    p = tmp_path / "eventos.jsonl"
    lb = LogBook(path=p)
    b = SimulatedBroker(PRICES); e = ExecutionEngine(b, logbook=lb); risk = RiskEngine(CFG)
    run_trade_pipeline([{"symbol": "SPY", "side": "BUY", "quantity": 10, "price": 100}],
                       _ps(), risk, e, logbook=lb)
    lines = p.read_text(encoding="utf-8").strip().splitlines()
    types = [json.loads(l)["type"] for l in lines]
    assert "risk_decision" in types and "order_sent" in types and "order_status" in types
