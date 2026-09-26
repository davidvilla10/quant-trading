"""Fase 8: PRIMERA orden de prueba en la cuenta PAPER, por el pipeline completo.

Compra 1 accion de SPY (Strategy intent -> Risk Engine -> Execution -> IBKR),
verifica el fill, lo registra en logs/paper_test.jsonl, y la vende para quedar a
cero. Es dinero FICTICIO. Requiere TWS abierto en Paper con la API SIN 'solo lectura'.
"""
import os
import time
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
SYMBOL = "SPY"


def price_of(broker, symbol):
    broker.ib.reqMarketDataType(3)          # 3 = datos retrasados (sin suscripcion)
    c = broker._contract(symbol)
    t = broker.ib.reqMktData(c, "", False, False)
    for _ in range(5):
        broker.ib.sleep(1)
        p = t.marketPrice()
        if p and not isnan(p) and p > 0:
            return float(p)
    if t.close and not isnan(t.close):
        return float(t.close)
    return 600.0                            # ultimo recurso solo para el check de riesgo


def poll_status(broker, coid, seconds=12):
    for _ in range(seconds):
        broker.ib.sleep(1)
        st = broker.get_order_status(coid)
        if st and st.status in ("FILLED", "REJECTED", "CANCELLED"):
            return st
    return broker.get_order_status(coid)


def build_state(broker, price):
    s = broker.account_summary()
    eq = float(s.get("NetLiquidation", 1_000_000))
    cash = float(s.get("TotalCashValue", eq))
    pos = broker.get_positions()
    prices = {SYMBOL: price, **{k: price for k in pos}}
    return PortfolioState(eq, cash, pos, prices, eq, eq, eq, set())


def main():
    lb = LogBook(path="logs/paper_test.jsonl", echo=False)
    broker = IBKRBroker(host=HOST, port=PORT, client_id=CID, readonly=False)
    if not broker.connect():
        print("No se pudo conectar. TWS abierto en Paper y API sin 'solo lectura'?")
        return
    print(f"Conectado a {broker.managed_accounts()}")
    try:
        price = price_of(broker, SYMBOL)
        print(f"Precio de referencia {SYMBOL}: {price:.2f}")

        # ---- COMPRA 1 SPY por el pipeline ----
        ps = build_state(broker, price)
        print(f"\nEstado: equity {ps.equity:.0f}, cash {ps.cash:.0f}, posiciones {ps.positions}")
        print(">>> Enviando COMPRA de 1 SPY por el pipeline (Strategy->Risk->Execution->IBKR)...")
        res = run_trade_pipeline([{"symbol": SYMBOL, "side": "BUY", "quantity": 1, "price": price}],
                                 ps, RiskEngine.from_yaml("config/risk.yaml"),
                                 ExecutionEngine(broker, logbook=lb), logbook=lb, id_prefix="buy")
        action, exres = res[0]
        print(f"    Riesgo: {action} | Ejecucion enviada: {exres.sent if exres else False}")
        coid_buy = "buy-SPY-0"
        st = poll_status(broker, coid_buy)
        print(f"    Estado de la orden: {st.status if st else 'sin estado'} "
              f"(filled {st.filled_qty if st else 0} @ {st.avg_price if st else 0:.2f})")

        # ---- Cerrar posicion (vender lo comprado) ----
        broker.ib.sleep(1)
        held = broker.get_positions().get(SYMBOL, 0.0)
        if held and held > 0 and st and st.status == "FILLED":
            print(f"\n>>> Posicion {SYMBOL}={held}. Vendiendo para quedar a cero...")
            ps2 = build_state(broker, price)
            res2 = run_trade_pipeline([{"symbol": SYMBOL, "side": "SELL", "quantity": held, "price": price}],
                                      ps2, RiskEngine.from_yaml("config/risk.yaml"),
                                      ExecutionEngine(broker, logbook=lb), logbook=lb, id_prefix="sell")
            st2 = poll_status(broker, "sell-SPY-0")
            print(f"    Venta: {st2.status if st2 else 'sin estado'} (filled {st2.filled_qty if st2 else 0})")
        elif st and st.status != "FILLED":
            print("\n    La compra no se ejecuto (mercado cerrado?). Cancelando la orden pendiente...")
            trade = broker._trades.get(coid_buy)
            if trade:
                broker.ib.cancelOrder(trade.order)
                broker.ib.sleep(2)
            print("    Orden cancelada.")

        broker.ib.sleep(1)
        print(f"\nPosiciones finales: {broker.get_positions() or '(a cero)'}")
        print(f"Eventos registrados en logs/paper_test.jsonl: {len(lb.events)}")
    finally:
        broker.disconnect()
        print("Desconectado.")


if __name__ == "__main__":
    main()
