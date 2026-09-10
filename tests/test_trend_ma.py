"""Tests de la señal del filtro de media movil."""
import numpy as np
import pandas as pd

from strategies.trend_ma import moving_average_filter


def _serie(vals):
    return pd.Series(np.array(vals, dtype=float),
                     index=pd.bdate_range("2020-01-01", periods=len(vals)))


def test_warmup_sin_senal():
    close = _serie(np.arange(1, 301))
    w = moving_average_filter(close, 50)
    assert (w.iloc[:49] == 0).all()  # sin media aun -> fuera


def test_tendencia_alcista_dentro():
    close = _serie(np.arange(1, 301))          # sube monotono
    w = moving_average_filter(close, 50)
    assert (w.iloc[60:] == 1).all()            # precio > media -> dentro


def test_tendencia_bajista_fuera():
    close = _serie(np.arange(300, 0, -1))      # baja monotono
    w = moving_average_filter(close, 50)
    assert (w.iloc[60:] == 0).all()            # precio < media -> fuera
