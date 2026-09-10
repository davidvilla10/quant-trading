"""Estrategia de tendencia: filtro de media movil larga (estilo Faber).

Regla: dentro (peso 1) si el precio de cierre esta por encima de su media movil
de 'window' dias; fuera (peso 0, a liquidez) si esta por debajo. Long-only.
La decision se toma en el cierre de T; el motor la ejecuta en la apertura de T+1.
"""
import pandas as pd


def moving_average_filter(close: pd.Series, window: int = 200) -> pd.Series:
    ma = close.rolling(window).mean()
    w = (close > ma).astype(float)
    w[ma.isna()] = 0.0          # durante el warmup no hay señal -> fuera
    return w.rename("w")
