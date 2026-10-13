# -*- coding: utf-8 -*-
"""Panel de escritorio de la cartera (Cartera C) - sin dependencias externas (tkinter).

Que hace:
  * Muestra la CARTERA actual (posiciones, precio, valor, peso, señal).
  * Muestra equity / caja / pico / drawdown / exposicion y el estado de SALUD.
  * Dibuja el historico de equity (track record) como mini-grafico.
  * Boton para LANZAR el proceso diario (run_daily.py) y ver su salida en vivo.

Lee ficheros que escribe run_daily.py (no recalcula nada):
  logs/portfolio_snapshot.json, logs/track_record.csv, logs/health_status.json

Arranque: doble clic en 'Panel Cartera.bat' (o: python dashboard.py).
"""
import csv
import json
import os
import queue
import subprocess
import sys
import threading
from pathlib import Path

import tkinter as tk
from tkinter import ttk

ROOT = Path(__file__).resolve().parent
LOGS = ROOT / "logs"

BG = "#0f1419"; FG = "#e6e6e6"; MUT = "#8a93a0"; CARD = "#1a222c"; ACC = "#2e9bff"
STATE_COLORS = {"ok": "#2ecc71", "warn": "#f39c12", "alert": "#e74c3c",
                "warming": "#7f8c8d", "error": "#e74c3c"}
STATE_TXT = {"ok": "SALUD OK", "warn": "AVISO", "alert": "ALERTA",
             "warming": "CALENTANDO", "error": "ERROR"}


def _read_json(p):
    try:
        return json.loads(Path(p).read_text(encoding="utf-8"))
    except Exception:
        return {}


def _read_track():
    p = LOGS / "track_record.csv"
    rows = []
    if p.exists():
        try:
            with open(p, encoding="utf-8") as f:
                for r in csv.DictReader(f):
                    rows.append(r)
        except Exception:
            pass
    # una fila por asof (ultima)
    byday = {}
    for r in rows:
        byday[r["asof"]] = r
    out = sorted(byday.values(), key=lambda r: r["asof"])
    return out


class Dashboard(tk.Tk):
    def __init__(self):
        super().__init__()
        self.title("Cartera C - Panel")
        self.configure(bg=BG)
        self.geometry("980x720")
        self.minsize(860, 620)
        self.q = queue.Queue()
        self.proc = None
        self._build()
        self.refresh()
        self.after(120, self._drain)

    # ---------- UI ----------
    def _build(self):
        style = ttk.Style(self)
        try:
            style.theme_use("clam")
        except Exception:
            pass
        style.configure("Treeview", background=CARD, fieldbackground=CARD, foreground=FG,
                        rowheight=26, borderwidth=0)
        style.configure("Treeview.Heading", background=BG, foreground=MUT, borderwidth=0)
        style.map("Treeview", background=[("selected", ACC)])

        # cabecera
        top = tk.Frame(self, bg=BG); top.pack(fill="x", padx=16, pady=(14, 6))
        tk.Label(top, text="Cartera C", font=("Segoe UI", 20, "bold"),
                 bg=BG, fg=FG).pack(side="left")
        self.health = tk.Label(top, text="--", font=("Segoe UI", 12, "bold"),
                               bg=MUT, fg="#000000", padx=14, pady=4)
        self.health.pack(side="right")
        self.asof = tk.Label(top, text="", font=("Segoe UI", 10), bg=BG, fg=MUT)
        self.asof.pack(side="right", padx=12)

        # fila de metricas
        self.cards = tk.Frame(self, bg=BG); self.cards.pack(fill="x", padx=16, pady=6)
        self.metric_lbls = {}
        for key, label in [("equity", "Equity"), ("drawdown", "Drawdown"),
                           ("peak", "Pico"), ("cash", "Caja"),
                           ("exposure", "Exposicion"), ("kill", "Kill switch")]:
            c = tk.Frame(self.cards, bg=CARD); c.pack(side="left", expand=True, fill="x", padx=4)
            tk.Label(c, text=label.upper(), font=("Segoe UI", 8), bg=CARD, fg=MUT).pack(pady=(8, 0))
            v = tk.Label(c, text="--", font=("Segoe UI", 14, "bold"), bg=CARD, fg=FG)
            v.pack(pady=(0, 8)); self.metric_lbls[key] = v

        mid = tk.Frame(self, bg=BG); mid.pack(fill="both", expand=True, padx=16, pady=6)

        # tabla cartera
        left = tk.Frame(mid, bg=BG); left.pack(side="left", fill="both", expand=True)
        tk.Label(left, text="Posiciones", font=("Segoe UI", 11, "bold"),
                 bg=BG, fg=FG).pack(anchor="w")
        cols = ("symbol", "signal", "shares", "price", "value", "weight")
        heads = {"symbol": "Activo", "signal": "Señal", "shares": "Acciones",
                 "price": "Precio", "value": "Valor", "weight": "Peso"}
        self.tree = ttk.Treeview(left, columns=cols, show="headings", height=8)
        for c in cols:
            self.tree.heading(c, text=heads[c])
            self.tree.column(c, anchor="center", width=90)
        self.tree.column("symbol", anchor="w", width=80)
        self.tree.pack(fill="both", expand=True, pady=4)

        # grafico equity
        tk.Label(left, text="Equity (track record)", font=("Segoe UI", 11, "bold"),
                 bg=BG, fg=FG).pack(anchor="w", pady=(8, 0))
        self.canvas = tk.Canvas(left, bg=CARD, height=150, highlightthickness=0)
        self.canvas.pack(fill="x", pady=4)

        # panel derecho: acciones + log
        right = tk.Frame(mid, bg=BG, width=300); right.pack(side="right", fill="y", padx=(12, 0))
        right.pack_propagate(False)
        self.run_btn = tk.Button(right, text="Lanzar proceso diario", font=("Segoe UI", 11, "bold"),
                                 bg=ACC, fg="#ffffff", activebackground="#1c7fd6", relief="flat",
                                 command=self.launch, pady=10)
        self.run_btn.pack(fill="x")
        self.skip = tk.BooleanVar(value=False)
        tk.Checkbutton(right, text="Saltar refresco de datos", var=self.skip, bg=BG, fg=MUT,
                       selectcolor=BG, activebackground=BG, activeforeground=FG,
                       font=("Segoe UI", 9)).pack(anchor="w", pady=(6, 2))
        tk.Button(right, text="Actualizar vista", command=self.refresh, bg=CARD, fg=FG,
                  relief="flat", font=("Segoe UI", 9)).pack(fill="x", pady=(0, 8))
        tk.Label(right, text="Salida", font=("Segoe UI", 10, "bold"), bg=BG, fg=MUT).pack(anchor="w")
        self.logbox = tk.Text(right, bg="#0a0d11", fg="#b8c2cc", font=("Consolas", 8),
                              wrap="word", relief="flat", height=20)
        self.logbox.pack(fill="both", expand=True, pady=4)

        self.alertbox = tk.Label(self, text="", font=("Segoe UI", 9), bg=BG, fg=MUT,
                                 justify="left", anchor="w")
        self.alertbox.pack(fill="x", padx=16, pady=(0, 10))

    # ---------- datos ----------
    def refresh(self):
        snap = _read_json(LOGS / "portfolio_snapshot.json")
        health = _read_json(LOGS / "health_status.json")
        self._fill_health(health)
        self._fill_metrics(snap)
        self._fill_table(snap)
        self._draw_equity(_read_track())

    def _fill_health(self, h):
        st = h.get("state", "warming")
        self.health.configure(text=STATE_TXT.get(st, st.upper()),
                              bg=STATE_COLORS.get(st, MUT))
        note = h.get("note", "")
        alerts = h.get("alerts", [])
        lines = []
        if note:
            lines.append(note)
        for a in alerts:
            lines.append(f"[{a.get('level')}] {a.get('metric')}: {a.get('message')}")
        self.alertbox.configure(text="  •  ".join(lines) if lines else
                                "Sin avisos. (La salud compara el paper real con la norma del backtest.)")

    def _fill_metrics(self, s):
        if not s:
            for v in self.metric_lbls.values():
                v.configure(text="--")
            self.asof.configure(text="sin datos: lanza el proceso diario")
            return
        eq = s.get("equity", 0.0); peak = s.get("peak", 0.0)
        self.metric_lbls["equity"].configure(text=f"{eq:,.0f} EUR")
        dd = s.get("drawdown", 0.0)
        ddl = self.metric_lbls["drawdown"]
        ddl.configure(text=f"{dd*100:.2f}%", fg="#e74c3c" if dd >= 0.15 else
                      ("#f39c12" if dd >= 0.08 else "#2ecc71"))
        self.metric_lbls["peak"].configure(text=f"{peak:,.0f}")
        self.metric_lbls["cash"].configure(text=f"{s.get('cash',0.0):,.0f}")
        self.metric_lbls["exposure"].configure(text=f"{s.get('exposure',0.0)*100:.0f}%")
        k = s.get("kill_switch", False)
        self.metric_lbls["kill"].configure(text="ACTIVO" if k else "off",
                                           fg="#e74c3c" if k else "#2ecc71")
        self.asof.configure(text=f"datos a {s.get('asof','?')} · actualizado {s.get('updated','?')}")

    def _fill_table(self, s):
        self.tree.delete(*self.tree.get_children())
        for h in s.get("holdings", []):
            sig = "LARGO" if h.get("signal") else "fuera"
            self.tree.insert("", "end", values=(
                h["symbol"], sig, f"{h['shares']:.4f}", f"{h['price']:.2f}",
                f"{h['value']:,.0f}", f"{h['weight']*100:.1f}%"))

    def _draw_equity(self, rows):
        c = self.canvas; c.delete("all")
        c.update_idletasks()
        w = c.winfo_width(); w = w if w > 50 else 600; hgt = 150
        pad = 28
        vals = []
        for r in rows:
            try:
                vals.append(float(r["equity"]))
            except Exception:
                pass
        if len(vals) < 2:
            c.create_text(w / 2, hgt / 2, text="Historico insuficiente (necesita >=2 dias de operacion)",
                          fill=MUT, font=("Segoe UI", 10))
            return
        lo, hi = min(vals), max(vals)
        rng = (hi - lo) or 1.0
        n = len(vals)
        def X(i): return pad + (w - 2 * pad) * i / (n - 1)
        def Y(v): return pad + (hgt - 2 * pad) * (1 - (v - lo) / rng)
        # linea base (capital inicial 10000) si cae en rango
        if lo <= 10000 <= hi:
            yb = Y(10000)
            c.create_line(pad, yb, w - pad, yb, fill="#3a4654", dash=(3, 3))
            c.create_text(pad + 2, yb - 8, text="10.000", fill=MUT, anchor="w", font=("Segoe UI", 7))
        pts = [coord for i, v in enumerate(vals) for coord in (X(i), Y(v))]
        up = vals[-1] >= vals[0]
        c.create_line(*pts, fill="#2ecc71" if up else "#e74c3c", width=2)
        c.create_text(w - pad, Y(vals[-1]) - 10, text=f"{vals[-1]:,.0f}",
                      fill=FG, anchor="e", font=("Segoe UI", 9, "bold"))

    # ---------- lanzar proceso ----------
    def launch(self):
        if self.proc is not None:
            return
        self.run_btn.configure(state="disabled", text="Ejecutando...")
        self.logbox.delete("1.0", "end")
        env = dict(os.environ)
        if self.skip.get():
            env["SKIP_REFRESH"] = "1"
        env["PYTHONIOENCODING"] = "utf-8"
        def worker():
            try:
                self.proc = subprocess.Popen(
                    [sys.executable, "-u", str(ROOT / "run_daily.py")],
                    cwd=str(ROOT), env=env, stdout=subprocess.PIPE,
                    stderr=subprocess.STDOUT, text=True, bufsize=1,
                    encoding="utf-8", errors="replace")
                for line in self.proc.stdout:
                    self.q.put(("log", line))
                self.proc.wait()
            except Exception as e:
                self.q.put(("log", f"\n[ERROR al lanzar] {e}\n"))
            finally:
                self.q.put(("done", None))
        threading.Thread(target=worker, daemon=True).start()

    def _drain(self):
        try:
            while True:
                kind, payload = self.q.get_nowait()
                if kind == "log":
                    self.logbox.insert("end", payload); self.logbox.see("end")
                elif kind == "done":
                    self.proc = None
                    self.run_btn.configure(state="normal", text="Lanzar proceso diario")
                    self.refresh()
        except queue.Empty:
            pass
        self.after(150, self._drain)


if __name__ == "__main__":
    Dashboard().mainloop()
