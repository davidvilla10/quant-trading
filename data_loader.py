"""
Descarga y guarda datos OHLCV de la cesta definida en config/universe.yaml.

Principios:
- Precios AJUSTADOS por splits y dividendos (auto_adjust=True); se registra en metadatos.
- Sin look-ahead: solo datos históricos hasta 'end'.
- Robusto: reintentos por activo y tolerancia a fallos (un fallo no aborta el resto).
- Un CSV por activo en data/raw/ + metadatos en data/raw/_metadata.json.
"""
from __future__ import annotations

import json
import time
from datetime import datetime, timezone
from pathlib import Path

import pandas as pd
import yaml
import yfinance as yf

ROOT = Path(__file__).resolve().parent
CONFIG_PATH = ROOT / "config" / "universe.yaml"
RAW_DIR = ROOT / "data" / "raw"
EXPECTED_COLS = ["Open", "High", "Low", "Close", "Volume"]


def load_config(path: Path = CONFIG_PATH) -> dict:
    with open(path, "r", encoding="utf-8") as f:
        return yaml.safe_load(f)


def download_one(ticker: str, start: str, end: str, retries: int = 3, pause: float = 3.0) -> pd.DataFrame:
    last_err = None
    for attempt in range(1, retries + 1):
        try:
            df = yf.download(ticker, start=start, end=end, auto_adjust=True,
                             progress=False, timeout=30)
        except Exception as e:  # errores de red u otros
            last_err, df = e, None
        if df is not None and not df.empty:
            if isinstance(df.columns, pd.MultiIndex):
                df.columns = df.columns.get_level_values(0)
            df = df[[c for c in EXPECTED_COLS if c in df.columns]].copy()
            df.index.name = "Date"
            return df
        if attempt < retries:
            print(f"    [reintento {attempt}/{retries - 1}] {ticker}: sin datos, espero {pause}s...")
            time.sleep(pause)
    raise RuntimeError(f"No se pudo descargar {ticker} tras {retries} intentos ({last_err})")


def save_one(ticker: str, df: pd.DataFrame) -> Path:
    RAW_DIR.mkdir(parents=True, exist_ok=True)
    out = RAW_DIR / f"{ticker}.csv"
    df.to_csv(out)
    return out


def main() -> None:
    cfg = load_config()
    tickers = cfg["tickers"]
    start, end = str(cfg["start"]), str(cfg["end"])

    print(f"Descargando {len(tickers)} activos | {start} -> {end} | ajustado=True\n")
    summary, failed = {}, []
    for t in tickers:
        try:
            df = download_one(t, start, end)
        except Exception as e:
            print(f"  {t:5s} FALLO: {e}")
            failed.append(t)
            continue
        save_one(t, df)
        summary[t] = {
            "rows": int(len(df)),
            "first": str(df.index.min().date()),
            "last": str(df.index.max().date()),
        }
        print(f"  {t:5s} {len(df):5d} filas   {summary[t]['first']} .. {summary[t]['last']}")

    metadata = {
        "downloaded_at_utc": datetime.now(timezone.utc).isoformat(),
        "source": "yfinance",
        "yfinance_version": yf.__version__,
        "adjustment": "auto_adjust=True (splits + dividendos)",
        "start": start,
        "end": end,
        "tickers_ok": list(summary),
        "tickers_failed": failed,
        "per_ticker": summary,
    }
    with open(RAW_DIR / "_metadata.json", "w", encoding="utf-8") as f:
        json.dump(metadata, f, indent=2, ensure_ascii=False)

    if failed:
        print(f"\n⚠ Fallaron {len(failed)}: {failed}. Vuelve a ejecutar 'python data_loader.py' para reintentarlos.")
    else:
        print(f"\nOK: {len(summary)} activos descargados. Metadatos -> {RAW_DIR / '_metadata.json'}")


if __name__ == "__main__":
    main()