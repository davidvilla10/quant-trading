"""Monitor de salud/anomalias de la estrategia.

Aprende la 'norma' del comportamiento en un periodo de referencia (train) y
enciende alertas cuando el comportamiento reciente se sale de esa norma. Es
puramente estadistico y determinista. NO decide operaciones ni es evidencia de
que la estrategia funcione: es una herramienta de vigilancia.

Calibracion (para evitar fatiga de alertas): la alerta COMPUESTA solo salta si el
drawdown supera el maximo historico O coinciden >= 2 senales de aviso a la vez.
"""
from __future__ import annotations

from dataclasses import dataclass

import numpy as np
import pandas as pd

TRADING_DAYS = 252


@dataclass
class Alert:
    metric: str
    level: str          # "WARN" | "ALERT"
    value: float
    reference: float
    message: str


def _metrics(equity: pd.Series, window: int) -> pd.DataFrame:
    rets = equity.pct_change()
    vol = rets.rolling(window).std(ddof=0) * np.sqrt(TRADING_DAYS)
    peak = equity.cummax()
    dd = 1.0 - equity / peak
    is_uw = dd > 1e-9
    grp = (~is_uw).cumsum()
    uw = is_uw.groupby(grp).cumsum()          # dias consecutivos bajo el agua
    winret = equity / equity.shift(window) - 1.0
    return pd.DataFrame({"vol": vol, "dd": dd, "uw": uw, "winret": winret})


class HealthMonitor:
    def __init__(self, window: int = 63, vol_k: float = 3.0):
        self.window = window
        self.vol_k = vol_k
        self.ref = {}

    def fit(self, reference_equity: pd.Series) -> "HealthMonitor":
        m = _metrics(reference_equity, self.window).dropna()
        self.ref = {
            "maxdd": float(m["dd"].max()),
            "vol_mean": float(m["vol"].mean()),
            "vol_std": float(m["vol"].std(ddof=0)),
            "uw_max": float(m["uw"].max()),
            "ret_p5": float(m["winret"].quantile(0.05)),
        }
        return self

    def evaluate(self, equity: pd.Series) -> pd.DataFrame:
        if not self.ref:
            raise RuntimeError("HealthMonitor no ajustado: llama a fit() primero")
        m = _metrics(equity, self.window)
        vol_thr = self.ref["vol_mean"] + self.vol_k * self.ref["vol_std"]
        m["alert_dd"] = m["dd"] > self.ref["maxdd"]
        m["warn_dd"] = (m["dd"] > 0.9 * self.ref["maxdd"]) & (~m["alert_dd"])
        m["alert_vol"] = m["vol"] > vol_thr
        m["alert_uw"] = m["uw"] > self.ref["uw_max"]
        m["alert_ret"] = m["winret"] < self.ref["ret_p5"]
        m["any_alert"] = m[["alert_dd", "alert_vol", "alert_uw", "alert_ret"]].any(axis=1)
        m["n_warn"] = m[["alert_vol", "alert_uw", "alert_ret"]].sum(axis=1).astype(int)
        m["alert"] = m["alert_dd"] | (m["n_warn"] >= 2)   # alerta COMPUESTA (accionable)
        return m

    def status(self, equity: pd.Series) -> list:
        """Alertas del ultimo dia de la serie."""
        m = self.evaluate(equity).iloc[-1]
        alerts = []
        if bool(m["alert_dd"]):
            alerts.append(Alert("drawdown", "ALERT", float(m["dd"]), self.ref["maxdd"],
                                "drawdown supera el maximo historico de referencia"))
        elif bool(m["warn_dd"]):
            alerts.append(Alert("drawdown", "WARN", float(m["dd"]), self.ref["maxdd"],
                                "drawdown se acerca al maximo historico"))
        if bool(m["alert_vol"]):
            alerts.append(Alert("volatilidad", "WARN", float(m["vol"]),
                                self.ref["vol_mean"] + self.vol_k * self.ref["vol_std"],
                                "volatilidad reciente anomala"))
        if bool(m["alert_uw"]):
            alerts.append(Alert("underwater", "WARN", float(m["uw"]), self.ref["uw_max"],
                                "tiempo bajo el agua mas largo que nunca en referencia"))
        if bool(m["alert_ret"]):
            alerts.append(Alert("retorno", "WARN", float(m["winret"]), self.ref["ret_p5"],
                                "racha de retorno inusualmente mala"))
        return alerts
