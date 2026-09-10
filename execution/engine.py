"""Execution Engine: envia ordenes al broker con seguridad.

- Comprueba la CONEXION antes de operar.
- Anti-duplicados: no reenvia una orden cuyo client_order_id ya conoce el broker
  (comprueba el estado REAL en el broker, no una copia local).
- NO asume ejecucion: tras enviar, relee el estado real del broker.
- Ante perdida de conexion despues de enviar, marca estado INCIERTO (a reconciliar),
  nunca asume que la orden no se ejecuto.
- Registra cada paso en el logbook.
"""
from __future__ import annotations

from dataclasses import dataclass

from execution.broker import Broker, BrokerOrder, OrderStatus


@dataclass
class ExecutionResult:
    sent: bool
    status: OrderStatus | None
    note: str


class ExecutionEngine:
    def __init__(self, broker: Broker, logbook=None):
        self.broker = broker
        self.log = logbook

    def _emit(self, t, **f):
        if self.log:
            self.log.log(t, **f)

    def submit(self, client_order_id: str, symbol: str, side: str, quantity: float,
               price: float | None = None, order_type: str = "MKT") -> ExecutionResult:
        if not self.broker.is_connected():
            self._emit("exec_abort", coid=client_order_id, reason="broker desconectado")
            return ExecutionResult(False, None, "broker desconectado")

        if client_order_id in self.broker.get_open_client_order_ids():
            st = self.broker.get_order_status(client_order_id)
            self._emit("exec_duplicate", coid=client_order_id, status=getattr(st, "status", None))
            return ExecutionResult(False, st, "orden ya conocida por el broker (no reenviada)")

        order = BrokerOrder(symbol, side, quantity, order_type, price, client_order_id)
        self._emit("order_sent", coid=client_order_id, symbol=symbol, side=side,
                   qty=quantity, order_type=order_type)
        try:
            self.broker.place_order(order)
        except ConnectionError as e:
            self._emit("exec_uncertain", coid=client_order_id, reason=str(e))
            return ExecutionResult(True, None, "estado incierto: reconciliar con el broker")

        confirmed = self.broker.get_order_status(client_order_id)
        self._emit("order_status", coid=client_order_id,
                   status=getattr(confirmed, "status", None),
                   filled=getattr(confirmed, "filled_qty", None),
                   avg_price=getattr(confirmed, "avg_price", None))
        return ExecutionResult(True, confirmed, confirmed.status if confirmed else "desconocido")
