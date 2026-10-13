"""Evaluacion de salud en OPERACION: aprende la norma del backtest canonico
(periodo train) y vigila el track record real de paper contra esa norma.

No decide operaciones. Es vigilancia estadistica determinista. Si hay pocos dias
de paper, lo dice honestamente ("calentando") en vez de inventar alertas.
"""
from __future__ import annotations

import json
from pathlib import Path

import pandas as pd

from monitoring.health import HealthMonitor
from backtests.canonical import build_live_equity

WINDOW = 63
REF_CACHE = "logs/health_reference.json"


def _train_end(root: Path) -> str:
    import yaml
    cfg = yaml.safe_load((root / "config" / "backtest.yaml").read_text(encoding="utf-8"))
    return str(cfg.get("train_end", "2018-12-31"))


def reference(root: Path, rebuild: bool = False) -> dict:
    """Parametros de la norma (5 floats), cacheados. Se reconstruyen con el replay train."""
    cache = root / REF_CACHE
    tend = _train_end(root)
    if cache.exists() and not rebuild:
        try:
            d = json.loads(cache.read_text(encoding="utf-8"))
            if d.get("train_end") == tend and "ref" in d:
                return d["ref"]
        except Exception:
            pass
    eq, _, _ = build_live_equity(root, start="2006-01-01", end=tend)
    ref = HealthMonitor(window=WINDOW).fit(eq).ref
    cache.parent.mkdir(parents=True, exist_ok=True)
    cache.write_text(json.dumps({"train_end": tend, "window": WINDOW, "ref": ref}, indent=2),
                     encoding="utf-8")
    return ref


def read_track_equity(root: Path) -> pd.Series:
    track = root / "logs" / "track_record.csv"
    if not track.exists():
        return pd.Series(dtype=float)
    df = pd.read_csv(track)
    if df.empty:
        return pd.Series(dtype=float)
    # una fila por dia asof (quedarse con la ultima ejecucion de cada dia)
    df = df.drop_duplicates(subset="asof", keep="last")
    s = pd.Series(df["equity"].astype(float).values,
                  index=pd.to_datetime(df["asof"]))
    return s.sort_index()


def assess(root: Path) -> dict:
    """Devuelve el estado de salud del ultimo dia de paper frente a la norma."""
    root = Path(root)
    eq = read_track_equity(root)
    n = len(eq)
    if n < 2:
        return {"state": "warming", "n_days": n, "window": WINDOW,
                "alerts": [], "note": "track record insuficiente (necesita >=2 dias)"}

    mon = HealthMonitor(window=WINDOW)
    mon.ref = reference(root)
    alerts = mon.status(eq)
    levels = [a.level for a in alerts]
    if any(lv == "ALERT" for lv in levels) or sum(1 for lv in levels if lv == "WARN") >= 2:
        state = "alert"
    elif levels:
        state = "warn"
    else:
        state = "ok"
    last = eq.iloc[-1]
    dd = float(1.0 - last / eq.cummax().iloc[-1])
    out = {"state": state, "n_days": n, "window": WINDOW,
           "equity": float(last), "drawdown": dd,
           "alerts": [{"metric": a.metric, "level": a.level, "value": a.value,
                       "reference": a.reference, "message": a.message} for a in alerts]}
    if n < WINDOW:
        out["note"] = f"vol/retorno aun calentando ({n}/{WINDOW} dias); dd/underwater ya activos"
    return out


if __name__ == "__main__":
    import sys
    r = Path(__file__).resolve().parent.parent
    sys.path.insert(0, str(r))
    print(json.dumps(assess(r), indent=2, ensure_ascii=False))
