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
                 readonly: bool = True, account: str | None = None):
        from ib_async import IB          # import perezoso: solo se necesita en vivo
        self.ib = IB()
        self.host, self.port, self.client_id = host, port, client_id
        self.readonly, self.account = readonly, account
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
    def _contract(self, symbol: str):
        from ib_async import Stock
        c = Stock(symbol, "SMART", "USD")
        self.ib.qualifyContracts(c)
        return c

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

    def get_open_client_order_ids(self) -> set:
        return set(self._trades.keys())
