"""Interfaz de broker (agnostica) + un broker SIMULADO para pruebas (paper-like).

La estrategia y el Execution Engine solo conocen esta interfaz. En la Fase 8 se
anadira un adaptador IBKR que la implemente; hoy usamos SimulatedBroker.
"""
from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass


@dataclass
class BrokerOrder:
    symbol: str
    side: str                       # "BUY" | "SELL"
    quantity: float
    order_type: str = "MKT"
    limit_price: float | None = None
    client_order_id: str | None = None


@dataclass
class OrderStatus:
    client_order_id: str
    broker_order_id: str | None
    status: str                     # SUBMITTED | FILLED | PARTIAL | REJECTED | CANCELLED
    filled_qty: float = 0.0
    avg_price: float = 0.0
    reason: str = ""


class Broker(ABC):
    @abstractmethod
    def connect(self) -> bool: ...
    @abstractmethod
    def is_connected(self) -> bool: ...
    @abstractmethod
    def place_order(self, order: BrokerOrder) -> OrderStatus: ...
    @abstractmethod
    def get_order_status(self, client_order_id: str): ...
    @abstractmethod
    def get_positions(self) -> dict: ...
    @abstractmethod
    def get_open_client_order_ids(self) -> set: ...


class SimulatedBroker(Broker):
    """Broker de mentira: llena market orders al precio dado (con slippage), mantiene
    posiciones y permite forzar rechazos / parciales / desconexion para tests."""

    def __init__(self, prices: dict, slippage_bps: float = 2.0, connected: bool = True,
                 reject_symbols=None, partial_fill=None, initial_cash: float = 10_000.0,
                 commission: float = 0.0, commission_min: float = 0.0,
                 commission_bps: float = 0.0):
        self.prices = dict(prices)
        self.slip = slippage_bps / 1e4
        self._connected = connected
        self.reject_symbols = set(reject_symbols or [])
        self.partial_fill = dict(partial_fill or {})   # symbol -> fraccion (0..1)
        self.positions = {}
        self._orders = {}
        self._counter = 0
        self.cash = float(initial_cash)
        self.commission = float(commission)
        self.commission_min = float(commission_min)
        self.commission_bps = float(commission_bps)
        self.commission_paid = 0.0

    def connect(self) -> bool:
        self._connected = True
        return True

    def disconnect(self) -> None:
        self._connected = False

    def is_connected(self) -> bool:
        return self._connected

    def set_price(self, symbol, price) -> None:
        self.prices[symbol] = price

    def place_order(self, order: BrokerOrder) -> OrderStatus:
        if not self._connected:
            raise ConnectionError("broker desconectado")
        coid = order.client_order_id
        if coid in self._orders:            # idempotencia: no reprocesar
            return self._orders[coid]
        self._counter += 1
        boid = f"SIM-{self._counter}"
        if order.symbol in self.reject_symbols:
            st = OrderStatus(coid, boid, "REJECTED", 0.0, 0.0, "rechazada por el broker")
            self._orders[coid] = st
            return st
        px = self.prices[order.symbol]
        frac = self.partial_fill.get(order.symbol, 1.0)
        qty = order.quantity * frac
        signed = qty if order.side == "BUY" else -qty
        exec_px = px * (1 + self.slip) if order.side == "BUY" else px * (1 - self.slip)
        self.positions[order.symbol] = self.positions.get(order.symbol, 0.0) + signed
        self.cash -= signed * exec_px                      # compra resta caja; venta suma
        notional = qty * exec_px
        comm = (max(self.commission_min, self.commission_bps / 1e4 * notional)
                if self.commission_bps > 0 else self.commission)
        self.cash -= comm                                   # comision por operacion
        self.commission_paid += comm
        status = "FILLED" if frac >= 1.0 else ("PARTIAL" if frac > 0 else "REJECTED")
        st = OrderStatus(coid, boid, status, qty, exec_px, "")
        self._orders[coid] = st
        return st

    def get_order_status(self, client_order_id: str):
        return self._orders.get(client_order_id)

    def get_positions(self) -> dict:
        return dict(self.positions)

    def net_liquidation(self) -> float:
        return self.cash + sum(self.positions.get(x, 0.0) * self.prices.get(x, 0.0)
                               for x in self.positions)

    def account_summary(self) -> dict:
        return {"NetLiquidation": self.net_liquidation(), "TotalCashValue": self.cash}

    def get_open_client_order_ids(self) -> set:
        return set(self._orders.keys())
