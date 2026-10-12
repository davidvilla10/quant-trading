"""Adaptador IBKR (via ib_async) que implementa la interfaz Broker.

Requiere TWS o IB Gateway abierto (en modo Paper: puerto 7497) con la API activada.
Mapea nuestro client_order_id al campo 'orderRef' de IB. En modo readonly no se
pueden enviar ordenes (lo controla TWS); usar para lectura hasta que se desactive.
"""
from __future__ import annotations

from execution.broker import Broker, BrokerOrder, OrderStatus

_STATUS_MAP = {
    "Filled": "FILLED",
    "ApiCancelled": "CANCELLED", "Cancelled": "CANCELLED",
    "PendingSubmit": "SUBMITTED", "PreSubmitted": "SUBMITTED", "Submitted": "SUBMITTED",
    "PendingCancel": "SUBMITTED", "Inactive": "REJECTED",
}


class IBKRBroker(Broker):
    def __init__(self, host: str = "127.0.0.1", port: int = 7497, client_id: int = 1,
                 readonly: bool = True, account: str | None = None, exec_map: dict | None = None):
        from ib_async import IB          # import perezoso: solo se necesita en vivo
        self.ib = IB()
        self.host, self.port, self.client_id = host, port, client_id
        self.readonly, self.account = readonly, account
        self.exec_map = exec_map or {}
        self._trades = {}                # orderRef (client_order_id) -> Trade

    # ---- conexion ----
    def connect(self) -> bool:
        if not self.ib.isConnected():
            self.ib.connect(self.host, self.port, clientId=self.client_id, readonly=self.readonly)
        return self.ib.isConnected()

    def disconnect(self) -> None:
        if self.ib.isConnected():
            self.ib.disconnect()

    def is_connected(self) -> bool:
        return self.ib.isConnected()

    # ---- lectura ----
    def managed_accounts(self) -> list:
        return list(self.ib.managedAccounts())

    def account_summary(self) -> dict:
        vals = self.ib.accountValues(self.account) if self.account else self.ib.accountValues()
        keys = ("NetLiquidation", "TotalCashValue", "AvailableFunds", "BuyingPower")
        return {v.tag: v.value for v in vals if v.tag in keys and (v.currency in ("", "EUR", "USD", "BASE"))}

    def get_positions(self) -> dict:
        return {p.contract.symbol: float(p.position) for p in self.ib.positions()}

    # ---- ordenes (no usar en modo readonly) ----
    def _contract(self, symbol: str, exchange: str = "SMART", currency: str = "USD"):
        # Si el simbolo logico (p.ej. SPY) tiene UCITS mapeado, resolver por ISIN.
        if symbol in self.exec_map:
            spec = self.exec_map[symbol]
            c, _ = self.contract_from_details(spec["isin"], spec.get("currency", "USD"))
            return c
        from ib_async import Stock
        c = Stock(symbol, exchange, currency)
        self.ib.qualifyContracts(c)
        return c

    def contract_details(self, symbol: str, exchange: str = "SMART", currency: str = "USD") -> dict:
        """Resuelve un simbolo y devuelve sus datos (lectura). conId=0 => no resuelto."""
        from ib_async import Stock
        c = Stock(symbol, exchange, currency)
        try:
            det = self.ib.reqContractDetails(c)
        except Exception as e:
            return {"symbol": symbol, "ok": False, "error": str(e)}
        if not det:
            return {"symbol": symbol, "ok": False, "error": "sin resultados"}
        d = det[0].contract
        return {"symbol": symbol, "ok": True, "conId": d.conId, "localSymbol": d.localSymbol,
                "primaryExchange": d.primaryExchange, "currency": d.currency,
                "longName": det[0].longName}

    def place_order(self, order: BrokerOrder) -> OrderStatus:
        from ib_async import MarketOrder, LimitOrder
        if not self.is_connected():
            raise ConnectionError("IBKR desconectado")
        if order.client_order_id in self._trades:
            return self.get_order_status(order.client_order_id)
        contract = self._contract(order.symbol)
        if order.order_type == "LMT":
            ibo = LimitOrder(order.side, order.quantity, order.limit_price)
        else:
            ibo = MarketOrder(order.side, order.quantity)
        ibo.orderRef = order.client_order_id
        ibo.tif = "DAY"            # fijar TIF explicitamente (evita el preset que cancela)
        ibo.outsideRth = False
        if self.account:
            ibo.account = self.account
        trade = self.ib.placeOrder(contract, ibo)
        self._trades[order.client_order_id] = trade
        self.ib.sleep(1)                 # esperar la primera actualizacion de estado
        return self._to_status(order.client_order_id, trade)

    def get_order_status(self, client_order_id: str):
        trade = self._trades.get(client_order_id)
        return self._to_status(client_order_id, trade) if trade else None

    def _to_status(self, coid, trade) -> OrderStatus:
        st = trade.orderStatus
        status = _STATUS_MAP.get(st.status, st.status.upper())
        if status == "SUBMITTED" and float(st.filled) > 0:
            status = "PARTIAL"
        return OrderStatus(coid, str(trade.order.orderId), status,
                           float(st.filled), float(st.avgFillPrice or 0.0), "")

    def details_by_isin(self, isin: str, currency: str = "USD") -> dict:
        """Resuelve un fondo por ISIN (autoritativo) probando varias bolsas UE.
        Devuelve el contrato resuelto con su nombre para VERIFICAR (lectura)."""
        from ib_async import Contract
        for exch in ("LSEETF", "SMART", "IBIS", "AEB", "BVME"):
            c = Contract(secType="STK", exchange=exch, currency=currency,
                         secIdType="ISIN", secId=isin)
            try:
                det = self.ib.reqContractDetails(c)
            except Exception:
                det = None
            if det:
                d = det[0].contract
                return {"ok": True, "isin": isin, "symbol": d.symbol, "conId": d.conId,
                        "exchange": exch, "primaryExchange": d.primaryExchange,
                        "currency": d.currency, "longName": det[0].longName}
        return {"ok": False, "isin": isin, "error": "no resuelto (SMART/LSEETF/IBIS/AEB/BVME)"}

    def contract_from_details(self, isin: str, currency: str = "USD"):
        """Contrato cualificado (con conId) para operar, resuelto por ISIN."""
        from ib_async import Contract
        d = self.details_by_isin(isin, currency)
        if not d["ok"]:
            raise ValueError(f"ISIN no resuelto: {isin}")
        c = Contract(secType="STK", conId=d["conId"], exchange="SMART", currency=d["currency"])
        self.ib.qualifyContracts(c)
        return c, d

    def get_open_client_order_ids(self) -> set:
        return set(self._trades.keys())
