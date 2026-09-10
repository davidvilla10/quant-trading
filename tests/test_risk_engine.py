"""Tests del Risk Engine: un limite por prueba + kill switch."""
import pytest

from risk.engine import RiskEngine, Order, PortfolioState

CFG = {
    "max_risk_per_trade_pct": 2.0, "max_position_pct": 20.0, "max_total_exposure_pct": 100.0,
    "max_sector_exposure_pct": 40.0, "max_positions": 4, "max_daily_loss_pct": 3.0,
    "max_weekly_loss_pct": 6.0, "max_drawdown_pct": 20.0,
    "allowed_symbols": ["SPY", "QQQ", "IWM", "XLK", "TLT", "GLD"],
    "sectors": {"SPY": "equity_broad", "QQQ": "equity_tech", "IWM": "equity_small",
                "XLK": "equity_tech", "TLT": "bonds", "GLD": "gold"},
}
PRICES = {s: 100.0 for s in CFG["allowed_symbols"]}


def ps(**kw):
    base = dict(equity=10_000.0, cash=10_000.0, positions={}, prices=dict(PRICES),
                peak_equity=10_000.0, day_start_equity=10_000.0, week_start_equity=10_000.0,
                pending_order_ids=set())
    base.update(kw)
    return PortfolioState(**base)


def eng():
    return RiskEngine(CFG)


def test_aprueba_orden_dentro_de_limites():
    d = eng().check_order(Order("SPY", "BUY", 10, 100), ps())  # 1000 = 10%
    assert d.action == "APPROVE" and d.approved_quantity == 10


def test_tamano_maximo_posicion():
    d = eng().check_order(Order("SPY", "BUY", 30, 100), ps())  # 3000 = 30% > 20%
    assert d.action == "REDUCE" and d.approved_quantity == pytest.approx(20)


def test_exposicion_total_y_caja_sin_apalancamiento():
    state = ps(positions={"GLD": 90}, cash=1_000.0)  # 9000 invertido, equity 10000
    d = eng().check_order(Order("SPY", "BUY", 50, 100), state)  # pediria 5000
    assert d.action == "REDUCE" and d.approved_quantity == pytest.approx(10)


def test_exposicion_por_sector():
    state = ps(positions={"XLK": 30}, cash=7_000.0)  # 3000 en equity_tech
    d = eng().check_order(Order("QQQ", "BUY", 30, 100), state)  # QQQ tambien equity_tech
    assert d.action == "REDUCE" and d.approved_quantity == pytest.approx(10)
    assert "sector" in d.reasons[0]


def test_max_numero_posiciones():
    state = ps(positions={"SPY": 5, "QQQ": 5, "TLT": 5, "GLD": 5}, cash=8_000.0)
    d = eng().check_order(Order("IWM", "BUY", 5, 100), state)
    assert d.action == "REJECT"


def test_simbolo_no_permitido():
    d = eng().check_order(Order("NVDA", "BUY", 1, 100), ps())
    assert d.action == "REJECT"


def test_orden_duplicada():
    d = eng().check_order(Order("SPY", "BUY", 1, 100, order_id="x1"),
                          ps(pending_order_ids={"x1"}))
    assert d.action == "REJECT"


def test_no_permite_corto():
    state = ps(positions={"SPY": 10}, cash=9_000.0)
    d = eng().check_order(Order("SPY", "SELL", 25, 100), state)
    assert d.action == "REDUCE" and d.approved_quantity == pytest.approx(10)


def test_kill_switch_drawdown_bloquea_compras_no_ventas():
    e = eng()
    state = ps(equity=7_900.0, peak_equity=10_000.0, day_start_equity=8_000.0,
               week_start_equity=8_000.0, positions={"SPY": 79}, cash=100.0)
    breaches = e.update_portfolio_gate(state)
    assert e.kill_switch_active and any("drawdown" in b for b in breaches)
    assert e.check_order(Order("QQQ", "BUY", 1, 100), state).action == "REJECT"
    assert e.check_order(Order("SPY", "SELL", 10, 100), state).action == "APPROVE"
    e.reset_kill_switch()
    assert not e.kill_switch_active


def test_kill_switch_perdida_diaria():
    e = eng()
    state = ps(equity=9_600.0, day_start_equity=10_000.0)  # -4% > 3%
    breaches = e.update_portfolio_gate(state)
    assert e.kill_switch_active and any("diaria" in b for b in breaches)
