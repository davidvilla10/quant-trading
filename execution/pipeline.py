"""Orquesta el lazo: intencion de estrategia -> Risk Engine -> Execution Engine.

El Risk Engine tiene PRIORIDAD: si rechaza, no se envia nada; si reduce, se envia
la cantidad recortada. Cada decision de riesgo y cada resultado se registran.
"""
from __future__ import annotations

from risk.engine import Order as RiskOrder


def run_trade_pipeline(intents, portfolio_state, risk_engine, exec_engine,
                       logbook=None, id_prefix="ord"):
    results = []
    for i, intent in enumerate(intents):
        coid = f"{id_prefix}-{intent['symbol']}-{i}"
        ro = RiskOrder(intent["symbol"], intent["side"], intent["quantity"],
                       intent["price"], order_id=coid)
        decision = risk_engine.check_order(ro, portfolio_state)
        if logbook:
            logbook.log("risk_decision", coid=coid, symbol=intent["symbol"], side=intent["side"],
                        requested=intent["quantity"], approved=decision.approved_quantity,
                        action=decision.action, reasons=decision.reasons)
        if not decision.approved or decision.approved_quantity <= 0:
            results.append(("REJECTED_BY_RISK", None))
            continue
        res = exec_engine.submit(coid, intent["symbol"], intent["side"],
                                 decision.approved_quantity,
                                 intent.get("limit_price", intent.get("price")),
                                 intent.get("order_type", "MKT"))
        results.append((decision.action, res))
    return results
