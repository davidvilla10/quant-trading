"""Estrategias triviales SOLO para verificar el motor (no son 'la estrategia')."""
import pandas as pd


def buy_and_hold(close: pd.Series) -> pd.Series:
    return pd.Series(1.0, index=close.index, name="w")


def sma_crossover(close: pd.Series, fast: int = 50, slow: int = 200) -> pd.Series:
    f = close.rolling(fast).mean()
    s = close.rolling(slow).mean()
    w = (f > s).astype(float)
    w[f.isna() | s.isna()] = 0.0
    return w.rename("w")
