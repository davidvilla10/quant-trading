"""Fase 8: primera orden real en PAPER por el pipeline, operando el UCITS (CSPX)
con ORDEN LIMITADA. SPY (logico) -> CSPX (ISIN). Compra 1, verifica fill, vende.
Dinero FICTICIO. TWS en Paper, LSE abierto.

Precio: intenta datos de mercado (retrasados); si no hay, usa la variable de
entorno REF_PRICE (el precio que veas de CSPX en TWS). NO opera sin un precio valido.
"""
import os
from math import isnan

import yaml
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
LOGICAL = "SPY"
MAP = yaml.safe_load(open("config/execution_map.yaml", encoding="utf-8"))["execution"]


def _num(x):
    try:
        return float(x) if x is not None and not isnan(float(x)) and float(x) > 0 else None
    except Exception:
        return None


def get_price(broker, contract):
    ref = os.getenv("REF_PRICE")
    if ref:
        return _num(ref), "REF_PRICE (manual)"
    broker.ib.reqMarketDataType(3)                       # 3 = datos retrasados
    t = broker.ib.reqMktData(contract, "", False, False)
    last = close = bid = ask = None
    for _ in range(10):
        broker.ib.sleep(1)
        last = _num(t.last) or _num(getattr(t, "delayedLast", None))
        close = _num(t.close) or _num(getattr(t, "delayedClose", None))
        bid = _num(t.bid) or _num(getattr(t, "delayedBid", None))
        ask = _num(t.ask) or _num(getattr(t, "delayedAsk", None))
        if last or close or (bid and ask):
            break
    print(f"    Datos de mercado -> last={last} close={close} bid={bid} ask={ask} (tipo={t.marketDataType})")
    price = last or close or (round((bid + ask) / 2, 2) if bid and ask else None)
    return price, ("mercado" if price else "sin datos")


def poll(broker, coid, secs=15):
    for _ in range(secs):
        broker.ib.sleep(1)
        st = broker.get_order_status(coid)
        if st and st.status in ("FILLED", "REJECTED", "CANCELLED"):
            return st
    return broker.get_order_status(coid)


def state(broker, ucits, price):
    s = broker.account_summary()
    eq = float(s.get("NetLiquidation", 1_000_000)); cash = float(s.get("TotalCashValue", eq))
    pos = {LOGICAL: broker.get_positions().get(ucits, 0.0)}
    return PortfolioState(eq, cash, pos, {LOGICAL: price}, eq, eq, eq, set())


def main():
    lb = LogBook(path="logs/paper_test.jsonl")
    broker = IBKRBroker(host=HOST, port=PORT, client_id=CID, readonly=False, exec_map=MAP)
    if not broker.connect():
        print("No se pudo conectar. TWS en Paper y API sin 'solo lectura'?")
        return
    print(f"Conectado a {broker.managed_accounts()}")
    try:
        contract, det = broker.contract_from_details(MAP[LOGICAL]["isin"], MAP[LOGICAL]["currency"])
        ucits = det["symbol"]
        price, src = get_price(broker, contract)
        print(f"\n{LOGICAL} -> {ucits} ({det['longName']}) | precio {price} ({src})")
        if not price:
            print("\n  SIN PRECIO: tu cuenta paper no tiene datos de LSE. Dos opciones:")
            print("   (a) Mira el precio de CSPX en TWS y relanza asi (ej. 660):")
            print('       $env:REF_PRICE="660"; python test_ibkr_order.py')
            print("   (b) O habilitamos datos de mercado retrasados en la cuenta.")
            return

        buy_lim = round(price * 1.01, 2)      # cruza para llenar ya
        sell_lim = round(price * 0.99, 2)
        ps = state(broker, ucits, price)
        print(f"Estado: equity {ps.equity:.0f}, posiciones {ps.positions}")
        print(f">>> COMPRA 1 LMT @ {buy_lim} por el pipeline (SPY -> CSPX)...")
        run_trade_pipeline([{"symbol": LOGICAL, "side": "BUY", "quantity": 1, "price": price,
                             "order_type": "LMT", "limit_price": buy_lim}],
                           ps, RiskEngine.from_yaml("config/risk.yaml"),
                           ExecutionEngine(broker, logbook=lb), logbook=lb, id_prefix="buy")
        st = poll(broker, "buy-SPY-0")
        print(f"    Estado: {st.status if st else '-'} (filled {st.filled_qty if st else 0} @ {st.avg_price if st else 0:.2f})")

        broker.ib.sleep(1)
        held = broker.get_positions().get(ucits, 0.0)
        if st and st.status == "FILLED" and held > 0:
            print(f"\n>>> Vendiendo {held} {ucits} LMT @ {sell_lim} para quedar a cero...")
            run_trade_pipeline([{"symbol": LOGICAL, "side": "SELL", "quantity": held, "price": price,
                                 "order_type": "LMT", "limit_price": sell_lim}],
                               state(broker, ucits, price), RiskEngine.from_yaml("config/risk.yaml"),
                               ExecutionEngine(broker, logbook=lb), logbook=lb, id_prefix="sell")
            st2 = poll(broker, "sell-SPY-0")
            print(f"    Venta: {st2.status if st2 else '-'} (filled {st2.filled_qty if st2 else 0})")
        elif st and st.status != "FILLED":
            print(f"\n    No se ejecuto (estado {st.status if st else '?'}). Cancelando pendiente...")
            tr = broker._trades.get("buy-SPY-0")
            if tr:
                broker.ib.cancelOrder(tr.order); broker.ib.sleep(2)

        broker.ib.sleep(1)
        print(f"\nPosiciones finales: {broker.get_positions() or '(a cero)'}")
    finally:
        broker.disconnect()
        print("Desconectado.")


if __name__ == "__main__":
    main()
