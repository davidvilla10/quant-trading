"""Metricas de rendimiento a partir de la curva de capital y las operaciones."""
from __future__ import annotations

import numpy as np
import pandas as pd

TRADING_DAYS = 252


def compute_metrics(equity: pd.Series, exposure_flag: pd.Series, trades: list,
                    initial_capital: float) -> dict:
    eq = equity.astype(float)
    rets = eq.pct_change().dropna()
    years = (eq.index[-1] - eq.index[0]).days / 365.25
    total_return = eq.iloc[-1] / initial_capital - 1.0
    cagr = (eq.iloc[-1] / initial_capital) ** (1 / years) - 1.0 if years > 0 else np.nan
    vol = rets.std(ddof=0) * np.sqrt(TRADING_DAYS)
    sharpe = ((rets.mean() * TRADING_DAYS) / vol) if vol > 0 else np.nan
    running_max = eq.cummax()
    max_dd = (eq / running_max - 1.0).min()
    exposure = float(exposure_flag.mean())

    t_pnls = np.array([t["pnl"] for t in trades], dtype=float)
    t_rets = np.array([t["ret"] for t in trades], dtype=float)
    n = len(trades)
    wins, losses = t_pnls[t_pnls > 0], t_pnls[t_pnls < 0]
    gross_win = wins.sum() if len(wins) else 0.0
    gross_loss = -losses.sum() if len(losses) else 0.0

    return {
        "capital_inicial": float(initial_capital),
        "capital_final": float(eq.iloc[-1]),
        "rentabilidad_total": float(total_return),
        "CAGR": float(cagr),
        "volatilidad_anual": float(vol),
        "sharpe": float(sharpe),
        "max_drawdown": float(max_dd),
        "exposicion": exposure,
        "n_operaciones": int(n),
        "win_rate": float(len(wins) / n) if n else float("nan"),
        "profit_factor": float(gross_win / gross_loss) if gross_loss > 0 else float("nan"),
        "beneficio_medio": float(wins.mean()) if len(wins) else float("nan"),
        "perdida_media": float(losses.mean()) if len(losses) else float("nan"),
        "mejor_op": float(t_rets.max()) if n else float("nan"),
        "peor_op": float(t_rets.min()) if n else float("nan"),
        "dias": int(len(eq)),
        "anios": float(years),
    }
