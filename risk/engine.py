"""Risk Engine: guardian independiente con PRIORIDAD sobre la estrategia.

Recibe una orden propuesta + el estado de la cartera y devuelve APPROVE / REDUCE /
REJECT con motivos. Solo reduce o rechaza; NUNCA aumenta. Los limites viven en
config/risk.yaml y el codigo no los modifica en caliente. Ni la estrategia ni una
IA deben poder saltarse este modulo ni resetear el kill switch automaticamente.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path

import yaml


@dataclass
class Order:
    symbol: str
    side: str                 # "BUY" | "SELL"
    quantity: float
    price: float
    order_id: str | None = None
    stop_price: float | None = None


@dataclass
class PortfolioState:
    equity: float
    cash: float
    positions: dict           # symbol -> cantidad (largo, >= 0)
    prices: dict              # symbol -> precio actual
    peak_equity: float
    day_start_equity: float
    week_start_equity: float
    pending_order_ids: set = field(default_factory=set)


@dataclass
class RiskDecision:
    approved: bool
    approved_quantity: float
    action: str               # "APPROVE" | "REDUCE" | "REJECT"
    reasons: list = field(default_factory=list)


class RiskEngine:
    def __init__(self, config: dict):
        self.cfg = config
        self.sectors = config.get("sectors", {})
        self._kill = False
        self._kill_reasons = []

    @classmethod
    def from_yaml(cls, path):
        return cls(yaml.safe_load(Path(path).read_text(encoding="utf-8")))

    # ---------- gate global (kill switch) ----------
    def update_portfolio_gate(self, ps: PortfolioState) -> list:
        breaches = []
        if ps.peak_equity > 0 and ps.equity / ps.peak_equity - 1.0 <= -self.cfg["max_drawdown_pct"] / 100.0:
            breaches.append(f"drawdown > {self.cfg['max_drawdown_pct']}%")
        if ps.day_start_equity > 0 and ps.equity / ps.day_start_equity - 1.0 <= -self.cfg["max_daily_loss_pct"] / 100.0:
            breaches.append(f"perdida diaria > {self.cfg['max_daily_loss_pct']}%")
        if ps.week_start_equity > 0 and ps.equity / ps.week_start_equity - 1.0 <= -self.cfg["max_weekly_loss_pct"] / 100.0:
            breaches.append(f"perdida semanal > {self.cfg['max_weekly_loss_pct']}%")
        if breaches:
            self._kill = True
            self._kill_reasons = breaches
        return breaches

    @property
    def kill_switch_active(self) -> bool:
        return self._kill

    @property
    def kill_switch_reasons(self) -> list:
        return list(self._kill_reasons)

    def reset_kill_switch(self) -> None:
        """Reseteo MANUAL y deliberado. No debe invocarlo la estrategia ni una IA."""
        self._kill = False
        self._kill_reasons = []

    # ---------- validacion de orden ----------
    def check_order(self, order: Order, ps: PortfolioState) -> RiskDecision:
        # orden duplicada
        if order.order_id is not None and order.order_id in ps.pending_order_ids:
            return RiskDecision(False, 0.0, "REJECT", [f"orden duplicada ({order.order_id})"])
        # simbolo permitido
        allowed = self.cfg.get("allowed_symbols")
        if allowed is not None and order.symbol not in allowed:
            return RiskDecision(False, 0.0, "REJECT", [f"simbolo no permitido: {order.symbol}"])
        if order.side not in ("BUY", "SELL"):
            return RiskDecision(False, 0.0, "REJECT", [f"side invalido: {order.side}"])

        held = float(ps.positions.get(order.symbol, 0.0))

        # ---- SELL: reduce riesgo; solo evitamos ponernos cortos ----
        if order.side == "SELL":
            qty = min(order.quantity, held)
            if qty <= 1e-12:
                return RiskDecision(False, 0.0, "REJECT", ["no hay posicion que vender"])
            if qty < order.quantity - 1e-12:
                return RiskDecision(True, qty, "REDUCE", ["no se permite corto: recortado a la posicion existente"])
            return RiskDecision(True, qty, "APPROVE", ["ok"])

        # ---- BUY: aumenta riesgo; sujeto a kill switch y a todos los limites ----
        if self._kill:
            return RiskDecision(False, 0.0, "REJECT", ["kill switch activo: " + "; ".join(self._kill_reasons)])
        price = order.price
        if price <= 0:
            return RiskDecision(False, 0.0, "REJECT", ["precio invalido"])

        n_pos = sum(1 for s, q in ps.positions.items() if q > 1e-9)
        if held <= 1e-9 and n_pos >= self.cfg["max_positions"]:
            return RiskDecision(False, 0.0, "REJECT", [f"max posiciones alcanzado ({self.cfg['max_positions']})"])

        eq = ps.equity
        caps = {}
        caps["tamano_posicion"] = (self.cfg["max_position_pct"] / 100.0 * eq - held * price) / price
        sector = self.sectors.get(order.symbol)
        if sector is not None:
            sect_val = sum(ps.positions.get(s, 0.0) * ps.prices.get(s, 0.0)
                           for s, sec in self.sectors.items() if sec == sector)
            caps["exposicion_sector"] = (self.cfg["max_sector_exposure_pct"] / 100.0 * eq - sect_val) / price
        total_val = sum(ps.positions.get(s, 0.0) * ps.prices.get(s, 0.0) for s in ps.positions)
        caps["exposicion_total"] = (self.cfg["max_total_exposure_pct"] / 100.0 * eq - total_val) / price
        caps["caja"] = ps.cash / price
        if order.stop_price is not None and order.stop_price < price:
            caps["riesgo_por_operacion"] = (self.cfg["max_risk_per_trade_pct"] / 100.0 * eq) / (price - order.stop_price)

        binding = min(caps, key=caps.get)
        allowed_qty = max(0.0, min(order.quantity, caps[binding]))

        if allowed_qty <= 1e-9:
            return RiskDecision(False, 0.0, "REJECT", [f"sin margen (limitado por {binding})"])
        if allowed_qty < order.quantity - 1e-9:
            return RiskDecision(True, allowed_qty, "REDUCE", [f"limitado por {binding}"])
        return RiskDecision(True, order.quantity, "APPROVE", ["ok"])
