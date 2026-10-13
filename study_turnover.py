"""Estudio de reduccion de turnover con comisiones realistas.
Compara politicas de rebalanceo (bucle en vivo replayado) con el modelo de
comision IBKR. Reporta CAGR/MaxDD/Sharpe NETOS, operaciones y comisiones.
"""
from pathlib import Path
import pandas as pd, yaml
from execution.broker import SimulatedBroker
from risk.engine import RiskEngine
from observability.logbook import LogBook
from live.daily_cycle import run_cycle
from strategies.trend_ma import moving_average_filter
from qtio import load_prices

ROOT = Path(__file__).resolve().parent
cfg = yaml.safe_load((ROOT / "config" / "backtest.yaml").read_text(encoding="utf-8"))
RV = ["SPY","QQQ","IWM","XLK"]; DIV=["TLT","GLD"]; ALL6=RV+DIV
CAP=float(cfg["initial_capital"]); SLIP=float(cfg["slippage_bps"])
CMIN=float(cfg["commission_min"]); CBPS=float(cfg["commission_bps"])

bars = {s: load_prices(s) for s in ALL6}
sig = {s: (moving_average_filter(bars[s]["Close"],200) if s in RV else pd.Series(1.0,index=bars[s].index)).shift(1).fillna(0.0) for s in ALL6}
idx=None
for s in ALL6: idx = bars[s].index if idx is None else idx.intersection(bars[s].index)
idx=idx.sort_values(); idx=idx[idx>=pd.Timestamp("2006-01-01")]
# primer dia de negociacion de cada mes
month_starts=set()
prev=None
for d in idx:
    if prev is None or d.month!=prev.month: month_starts.add(d)
    prev=d

def band_for(policy,d):
    if policy=="flip-only": return None
    if policy=="banda 8pp": return 0.08
    if policy=="banda 15pp": return 0.15
    if policy=="mensual": return 0.0 if d in month_starts else None

def stats(s):
    r=s.pct_change().dropna(); yrs=(s.index[-1]-s.index[0]).days/365.25
    return ((s.iloc[-1]/s.iloc[0])**(1/yrs)-1, (s/s.cummax()-1).min(),
            (r.mean()*252)/(r.std(ddof=0)*252**0.5) if r.std() else float("nan"))

def run(policy):
    b=SimulatedBroker({s:float(bars[s]["Close"].iloc[0]) for s in ALL6}, slippage_bps=SLIP,
                      initial_cash=CAP, commission_min=CMIN, commission_bps=CBPS)
    risk=RiskEngine.from_yaml(ROOT/"config"/"risk.yaml"); lb=LogBook(); peak=CAP; eq=[]; fills=0
    for d in idx:
        prices={s:float(bars[s].loc[d,"Close"]) for s in ALL6}
        signals={s:float(sig[s].loc[d]) for s in ALL6}
        res,equity,peak,_=run_cycle(b,risk,lb,prices,signals,1/6,peak,
                                    rebalance_band=band_for(policy,d),cycle_tag=str(d.date()))
        fills+=sum(1 for _,r in res if r and getattr(r,"sent",False)
                   and getattr(r,"status",None) and r.status.status in ("FILLED","PARTIAL"))
        eq.append(equity)
    return pd.Series(eq,index=idx), fills, b.commission_paid

print(f"Comisiones: max({CMIN}, {CBPS/100:.3f}% nominal) | periodo {idx[0].date()}..{idx[-1].date()}\n")
print(f"{'politica':12} {'CAGR':>7} {'MaxDD':>8} {'Sharpe':>7} {'ops/año':>8} {'comis.tot':>10}")
for pol in ["flip-only","banda 8pp","banda 15pp","mensual"]:
    s,f,comm=run(pol); c,dd,sh=stats(s)
    # desglose test
    ct,ddt,sht=stats(s.loc["2019-01-01":])
    print(f"{pol:12} {c:+7.2%} {dd:8.2%} {sh:7.2f} {f/20.6:8.0f} {comm:10,.0f}   | TEST: CAGR {ct:+.1%} DD {ddt:.1%} Sharpe {sht:.2f}")
