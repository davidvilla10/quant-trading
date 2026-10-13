"""Un ciclo diario del sistema en vivo (agnostico al broker).

Pasos: precios+señales de hoy -> estado de cartera del broker -> kill switch
(drawdown) -> pesos objetivo (cartera C) -> ordenes diff -> Risk Engine ->
Execution -> broker -> log. Devuelve (resultados, equity, peak, kill_activo).
"""
from __future__ import annotations

from execution.engine import ExecutionEngine
from execution.pipeline import run_trade_pipeline
from risk.engine import PortfolioState

MIN_TRADE_EUR = 1.0        # ignorar ordenes irrisorias
# Por defecto se opera SOLO en cambios de señal (flip-only, minimo turnover).
# rebalance_band=0.05 añadiria rebalanceo por deriva >5pp si algun dia se quiere.


def run_cycle(broker, risk_engine, logbook, prices: dict, signals: dict,
              base_weight: float, peak_equity: float, rebalance_band: float | None = None,
              cycle_tag: str | None = None):
    if hasattr(broker, "prices"):
        broker.prices.update(prices)                 # el broker simulado casa a estos precios

    positions = broker.get_positions()
    summ = broker.account_summary()
    equity = float(summ.get("NetLiquidation", 0.0))
    cash = float(summ.get("TotalCashValue", equity))
    peak = max(peak_equity, equity)

    # Gate global: activa kill switch si se rompe el drawdown (bloquea compras).
    ps = PortfolioState(equity, cash, dict(positions), dict(prices), peak, equity, equity, set())
    breaches = risk_engine.update_portfolio_gate(ps)
    if breaches:
        logbook.log("kill_switch", breaches=breaches, equity=equity, peak=peak)

    # Pesos objetivo (cartera C). Se opera SOLO al cruzar (entrar/salir) o si la
    # deriva respecto al objetivo supera la banda de tolerancia -> poco turnover.
    intents = []
    for s, px in prices.items():
        if px <= 0 or equity <= 0:
            continue
        cur_w = positions.get(s, 0.0) * px / equity
        tgt_w = base_weight * signals.get(s, 0.0)
        crossing = (cur_w <= 1e-9) != (tgt_w <= 1e-9)        # entra o sale (cambio de señal)
        drift = rebalance_band is not None and abs(tgt_w - cur_w) >= rebalance_band
        if not (crossing or drift):                          # por defecto: solo cruces
            continue
        delta = (tgt_w * equity / px) - positions.get(s, 0.0)
        if abs(delta) * px < MIN_TRADE_EUR:
            continue
        side = "BUY" if delta > 0 else "SELL"
        lim = round(px * (1.005 if side == "BUY" else 0.995), 2)
        intents.append({"symbol": s, "side": side, "quantity": abs(delta), "price": px,
                        "order_type": "LMT", "limit_price": lim})

    logbook.log("cycle_start", equity=equity, cash=cash, peak=peak,
                kill=risk_engine.kill_switch_active, n_intents=len(intents))
    # id_prefix UNICO por ciclo: evita colision de client_order_id entre dias
    # (si se reusa el mismo id, el anti-duplicados del broker bloquearia la orden).
    prefix = "daily" if cycle_tag is None else f"daily-{cycle_tag}"
    results = run_trade_pipeline(intents, ps, risk_engine,
                                 ExecutionEngine(broker, logbook=logbook),
                                 logbook=logbook, id_prefix=prefix)
    equity_after = float(broker.account_summary().get("NetLiquidation", equity))
    logbook.log("cycle_end", equity=equity_after, positions=broker.get_positions())
    return results, equity_after, max(peak, equity_after), risk_engine.kill_switch_active
