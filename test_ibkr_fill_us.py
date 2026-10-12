"""Prueba de FILL end-to-end con una accion US (AAPL), donde SI hay datos de mercado.
Objetivo: demostrar que el pipeline completo (Risk -> Execution -> IBKR) ejecuta de
verdad. AAPL es una accion US suelta: operable por minorista UE (no es un ETF, no
necesita KID). Compra 1, verifica fill, vende. Dinero FICTICIO (paper).
"""
import os
from math import isnan

from dotenv import load_dotenv

from execution.ibkr_broker import IBKRBroker
from execution.engine import ExecutionEngine
from execution.pipeline import run_trade_pipeline
from observability.logbook import LogBook
from risk.engine import RiskEngine, PortfolioState

load_dotenv()
HOST = os.getenv("IBKR_HOST", "127.0.0.1")
PORT = int(os.getenv("IBKR_PORT", "7497"))
CID = int(os.getenv("IBKR_CLIENT_ID", "1"))
SYM = "AAPL"

# Risk config minimo que permite AAPL (solo para esta prueba)
RISK_CFG = {
    "max_risk_per_trade_pct": 2.0, "max_position_pct": 20.0, "max_total_exposure_pct": 100.0,
    "max_sector_exposure_pct": 40.0, "max_positions": 4, "max_daily_loss_pct": 3.0,
    "max_weekly_loss_pct": 6.0, "max_drawdown_pct": 20.0,
    "allowed_symbols": ["AAPL"], "sectors": {"AAPL": "tech"},
}


def _num(x):
    try:
        v = float(x)
        return v if v > 0 and not isnan(v) else None
    except Exception:
        return None


def get_price(broker, contract):
    ref = os.getenv("REF_PRICE")
    if ref:
        return _num(ref)
    broker.ib.reqMarketDataType(3)
    t = broker.ib.reqMktData(contract, "", False, False)
    for _ in range(10):
        broker.ib.sleep(1)
        p = (_num(t.last) or _num(getattr(t, "delayedLast", None)) or
             _num(t.close) or _num(getattr(t, "delayedClose", None)) or
             _num(t.ask) or _num(getattr(t, "delayedAsk", None)))
        if p:
            print(f"    Precio {SYM}: {p} (tipo={t.marketDataType})")
            return p
    print(f"    Sin datos para {SYM}.")
    return None


def poll(broker, coid, secs=15):
    for _ in range(secs):
        broker.ib.sleep(1)
        st = broker.get_order_status(coid)
        if st and st.status in ("FILLED", "REJECTED", "CANCELLED"):
            return st
    return broker.get_order_status(coid)


def state(broker, price):
    s = broker.account_summary()
    eq = float(s.get("NetLiquidation", 1_000_000)); cash = float(s.get("TotalCashValue", eq))
    return PortfolioState(eq, cash, {SYM: broker.get_positions().get(SYM, 0.0)},
                          {SYM: price}, eq, eq, eq, set())


def main():
    lb = LogBook(path="logs/paper_test.jsonl")
    broker = IBKRBroker(host=HOST, port=PORT, client_id=CID, readonly=False)   # sin exec_map: AAPL directo
    if not broker.connect():
        print("No conecta. TWS en Paper, API sin 'solo lectura'?")
        return
    print(f"Conectado a {broker.managed_accounts()}")
    try:
        contract = broker._contract(SYM)       # Stock AAPL SMART USD
        price = get_price(broker, contract)
        if not price:
            print("Sin precio para AAPL. Relanza con: $env:REF_PRICE=\"255\"; python test_ibkr_fill_us.py")
            return
        buy_lim, sell_lim = round(price * 1.01, 2), round(price * 0.99, 2)
        print(f">>> COMPRA 1 {SYM} LMT @ {buy_lim} por el pipeline...")
        run_trade_pipeline([{"symbol": SYM, "side": "BUY", "quantity": 1, "price": price,
                             "order_type": "LMT", "limit_price": buy_lim}],
                           state(broker, price), RiskEngine(RISK_CFG),
                           ExecutionEngine(broker, logbook=lb), logbook=lb, id_prefix="buy")
        st = poll(broker, "buy-AAPL-0")
        print(f"    Estado: {st.status if st else '-'} (filled {st.filled_qty if st else 0} @ {st.avg_price if st else 0:.2f})")
        broker.ib.sleep(1)
        held = broker.get_positions().get(SYM, 0.0)
        if st and st.status == "FILLED" and held > 0:
            print(f">>> Vendiendo {held} {SYM} LMT @ {sell_lim}...")
            run_trade_pipeline([{"symbol": SYM, "side": "SELL", "quantity": held, "price": price,
                                 "order_type": "LMT", "limit_price": sell_lim}],
                               state(broker, price), RiskEngine(RISK_CFG),
                               ExecutionEngine(broker, logbook=lb), logbook=lb, id_prefix="sell")
            st2 = poll(broker, "sell-AAPL-0")
            print(f"    Venta: {st2.status if st2 else '-'} (filled {st2.filled_qty if st2 else 0})")
        elif st and st.status != "FILLED":
            tr = broker._trades.get("buy-AAPL-0")
            if tr:
                broker.ib.cancelOrder(tr.order); broker.ib.sleep(2)
            print("    No lleno; orden cancelada.")
        broker.ib.sleep(1)
        print(f"\nPosiciones finales: {broker.get_positions() or '(a cero)'}")
    finally:
        broker.disconnect()
        print("Desconectado.")


if __name__ == "__main__":
    main()
