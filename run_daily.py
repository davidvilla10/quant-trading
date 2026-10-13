"""Fase 11/12: ejecuta UN ciclo diario de la cartera C contra el broker SIMULADO,
refrescando datos y acumulando un track record (logs/track_record.csv) para el
paper trading prolongado. Señales desde NUESTROS datos (yfinance).

Variables de entorno opcionales:
  SKIP_REFRESH=1   -> no re-descargar datos (usa los de data/raw)
"""
import csv
import datetime as dt
import json
import os
from pathlib import Path

import yaml

from execution.broker import SimulatedBroker
from risk.engine import RiskEngine
from observability.logbook import LogBook
from live.daily_cycle import run_cycle
from strategies.trend_ma import moving_average_filter
from qtio import load_prices
from monitoring.live_health import assess

ROOT = Path(__file__).resolve().parent
cfg = yaml.safe_load((ROOT / "config" / "backtest.yaml").read_text(encoding="utf-8"))
RV = ["SPY", "QQQ", "IWM", "XLK"]; DIV = ["TLT", "GLD"]; ALL6 = RV + DIV
STATE = ROOT / "logs" / "sim_state.json"
TRACK = ROOT / "logs" / "track_record.csv"
CAP = float(cfg["initial_capital"])


def refresh_data():
    if os.getenv("SKIP_REFRESH"):
        return "omitido (SKIP_REFRESH)"
    try:
        from data_loader import download_one, save_one
        today = dt.date.today().isoformat()
        for t in ALL6:
            save_one(t, download_one(t, str(cfg["train_start"]), today))
        return "ok"
    except Exception as e:
        return f"sin refrescar ({type(e).__name__}); uso datos existentes"


def latest():
    prices, signals = {}, {}
    for s in ALL6:
        close = load_prices(s)["Close"]
        prices[s] = float(close.iloc[-1])
        signals[s] = float(moving_average_filter(close, 200).iloc[-1]) if s in RV else 1.0
    return prices, signals, load_prices("SPY").index[-1].date()


def load_state():
    if STATE.exists():
        d = json.loads(STATE.read_text(encoding="utf-8"))
        return float(d["cash"]), dict(d["positions"]), float(d["peak"])
    return CAP, {}, CAP


def save_state(cash, positions, peak):
    STATE.parent.mkdir(parents=True, exist_ok=True)
    STATE.write_text(json.dumps({"cash": cash, "positions": positions, "peak": peak}, indent=2),
                     encoding="utf-8")


def append_track(asof, equity, peak, expo, kill, n_fill):
    TRACK.parent.mkdir(parents=True, exist_ok=True)
    new = not TRACK.exists()
    with open(TRACK, "a", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        if new:
            w.writerow(["run_ts", "asof", "equity", "peak", "exposure", "kill", "n_fill"])
        w.writerow([dt.datetime.now().isoformat(timespec="seconds"), asof,
                    round(equity, 2), round(peak, 2), round(expo, 4), int(kill), n_fill])


def main():
    print(f"Refresco de datos: {refresh_data()}")
    prices, signals, asof = latest()
    cash, positions, peak = load_state()
    broker = SimulatedBroker(prices, slippage_bps=float(cfg["slippage_bps"]), initial_cash=cash,
                             commission_min=float(cfg.get("commission_min", 0.0)),
                             commission_bps=float(cfg.get("commission_bps", 0.0)))
    broker.positions = dict(positions)
    risk = RiskEngine.from_yaml(ROOT / "config" / "risk.yaml")
    lb = LogBook(path=str(ROOT / "logs" / "daily.jsonl"))

    print(f"\n=== CICLO DIARIO {asof} (broker SIMULADO) ===")
    print("Señales:", {s: int(signals[s]) for s in ALL6})
    results, equity, peak, kill = run_cycle(broker, risk, lb, prices, signals, 1.0 / len(ALL6), peak,
                                            rebalance_band=float(cfg.get("rebalance_band", 0.08)),
                                            cycle_tag=str(asof))
    expo = sum(broker.positions.get(s, 0) * prices[s] for s in ALL6) / equity if equity else 0.0
    save_state(broker.cash, broker.get_positions(), peak)

    def _st(r):
        return r.status.status if (r and getattr(r, "status", None)) else "REJECTED_BY_RISK"
    n_fill = sum(1 for _, r in results if _st(r) == "FILLED")
    append_track(asof, equity, peak, expo, kill, n_fill)

    # Snapshot de cartera para la interfaz de escritorio (solo lectura de ficheros).
    pos = broker.get_positions()
    holdings = []
    for sym in ALL6:
        sh = float(pos.get(sym, 0.0)); val = sh * prices[sym]
        holdings.append({"symbol": sym, "shares": round(sh, 4), "price": round(prices[sym], 2),
                         "value": round(val, 2), "weight": round(val / equity, 4) if equity else 0.0,
                         "signal": int(signals[sym])})
    dd = round(1.0 - equity / peak, 4) if peak else 0.0
    (ROOT / "logs" / "portfolio_snapshot.json").write_text(json.dumps({
        "asof": str(asof), "updated": dt.datetime.now().isoformat(timespec="seconds"),
        "equity": round(equity, 2), "cash": round(broker.cash, 2), "peak": round(peak, 2),
        "drawdown": dd, "exposure": round(expo, 4), "kill_switch": bool(kill),
        "n_fill": n_fill, "holdings": holdings}, indent=2, ensure_ascii=False), encoding="utf-8")

    # Monitor de salud: compara el track record real con la norma del backtest train.
    try:
        health = assess(ROOT)
    except Exception as e:
        health = {"state": "error", "note": f"{type(e).__name__}: {e}", "alerts": []}
    (ROOT / "logs" / "health_status.json").write_text(
        json.dumps({**health, "asof": str(asof),
                    "checked": dt.datetime.now().isoformat(timespec="seconds")},
                   indent=2, ensure_ascii=False), encoding="utf-8")

    print(f"\nEquity: {equity:,.2f}  (inicial {CAP:,.0f}, peak {peak:,.2f})  | kill switch: {kill}")
    print(f"Ordenes FILLED este ciclo: {n_fill}")
    for action, r in results:
        print(f"   {action:16} {_st(r)}")
    pos = {k: round(v, 4) for k, v in broker.get_positions().items() if abs(v) > 1e-9}
    print("Posiciones:", pos or "(a cero)")
    print(f"Exposicion bruta: {expo*100:.0f}%")
    _emoji = {"ok": "OK", "warn": "AVISO", "alert": "ALERTA", "warming": "calentando", "error": "error"}
    print(f"\nSalud: {_emoji.get(health.get('state'), health.get('state'))}"
          + (f" - {health['note']}" if health.get('note') else ""))
    for a in health.get("alerts", []):
        print(f"   [{a['level']}] {a['metric']}: {a['message']}")
    print(f"\nRegistro anadido a {TRACK.name}")


if __name__ == "__main__":
    main()
