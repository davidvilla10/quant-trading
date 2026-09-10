"""Pruebas de calidad de los datos descargados en data/raw/."""
from pathlib import Path

import pandas as pd
import pytest
import yaml

ROOT = Path(__file__).resolve().parents[1]
RAW_DIR = ROOT / "data" / "raw"
OHLC = ["Open", "High", "Low", "Close"]
TOL = 1e-6  # tolerancia para ruido de coma flotante


def _tickers():
    cfg = yaml.safe_load((ROOT / "config" / "universe.yaml").read_text(encoding="utf-8"))
    return cfg["tickers"]


def _load(ticker):
    path = RAW_DIR / f"{ticker}.csv"
    assert path.exists(), f"No existe {path.name}; ejecuta data_loader.py"
    return pd.read_csv(path, parse_dates=["Date"], index_col="Date")


@pytest.mark.parametrize("ticker", _tickers())
def test_no_vacio_y_columnas(ticker):
    df = _load(ticker)
    assert len(df) > 0, "DataFrame vacio"
    for col in OHLC + ["Volume"]:
        assert col in df.columns, f"Falta columna {col}"


@pytest.mark.parametrize("ticker", _tickers())
def test_fechas_ordenadas_y_unicas(ticker):
    df = _load(ticker)
    assert df.index.is_monotonic_increasing, "Fechas no ordenadas"
    assert df.index.is_unique, "Fechas duplicadas"


@pytest.mark.parametrize("ticker", _tickers())
def test_sin_nan(ticker):
    df = _load(ticker)
    n = int(df[OHLC + ["Volume"]].isna().sum().sum())
    assert n == 0, f"{n} valores NaN"


@pytest.mark.parametrize("ticker", _tickers())
def test_precios_positivos(ticker):
    df = _load(ticker)
    assert (df[OHLC] > 0).all().all(), "Hay precios <= 0"
    assert (df["Volume"] >= 0).all(), "Hay volumen negativo"


@pytest.mark.parametrize("ticker", _tickers())
def test_coherencia_ohlc(ticker):
    df = _load(ticker)
    assert (df["High"] >= df["Low"] - TOL).all(), "High < Low"
    assert (df["High"] >= df[["Open", "Close"]].max(axis=1) - TOL).all(), "High < max(Open, Close)"
    assert (df["Low"] <= df[["Open", "Close"]].min(axis=1) + TOL).all(), "Low > min(Open, Close)"
