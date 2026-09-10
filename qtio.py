"""Utilidades de E/S de datos."""
from pathlib import Path

import pandas as pd

RAW = Path(__file__).resolve().parent / "data" / "raw"


def load_prices(ticker: str) -> pd.DataFrame:
    df = pd.read_csv(RAW / f"{ticker}.csv", parse_dates=["Date"], index_col="Date")
    return df.sort_index()
