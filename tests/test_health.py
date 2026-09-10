"""Tests del monitor de salud."""
import numpy as np
import pandas as pd

from monitoring.health import HealthMonitor


def _equity(vals):
    return pd.Series(np.array(vals, float),
                     index=pd.bdate_range("2015-01-01", periods=len(vals)))


def _calma(n=600, drift=0.0003, vol=0.005, seed=0):
    rng = np.random.default_rng(seed)
    r = rng.normal(drift, vol, n)
    return _equity(10000 * np.cumprod(1 + r))


def test_serie_normal_sin_alertas():
    eq = _calma(seed=1)
    mon = HealthMonitor(window=63).fit(eq.iloc[:400])
    # evaluamos la propia referencia extendida: no debe disparar alerta de drawdown
    status = mon.status(eq.iloc[:400])
    assert all(a.metric != "drawdown" or a.level != "ALERT" for a in status)


def test_crash_dispara_alerta_drawdown():
    eq = _calma(seed=2)
    mon = HealthMonitor(window=63).fit(eq)
    # inyectamos un desplome del 30% al final
    crash = eq.copy()
    tail = pd.Series(eq.iloc[-1] * np.linspace(1.0, 0.70, 40),
                     index=pd.bdate_range(eq.index[-1] + pd.Timedelta(days=1), periods=40))
    crash = pd.concat([crash, tail])
    alerts = mon.status(crash)
    assert any(a.metric == "drawdown" and a.level == "ALERT" for a in alerts)


def test_determinismo():
    eq = _calma(seed=3)
    mon = HealthMonitor().fit(eq.iloc[:300])
    d1 = mon.evaluate(eq)["any_alert"].to_numpy()
    d2 = mon.evaluate(eq)["any_alert"].to_numpy()
    assert np.array_equal(d1, d2)
