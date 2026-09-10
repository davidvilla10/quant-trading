"""Registro estructurado de eventos (JSONL) para reconstruir cualquier decision.

Cada evento lleva timestamp UTC, tipo y campos libres. Se puede escribir a un
archivo .jsonl (en logs/, no versionado) y/o mantener en memoria. Objetivo:
poder responder luego "por que el bot compro X a las 15:32".
"""
from __future__ import annotations

import datetime
import json
from pathlib import Path


class LogBook:
    def __init__(self, path=None, echo: bool = False):
        self.events = []
        self.path = Path(path) if path else None
        self.echo = echo
        if self.path:
            self.path.parent.mkdir(parents=True, exist_ok=True)

    def log(self, event_type: str, **fields) -> dict:
        ev = {"ts": datetime.datetime.now(datetime.timezone.utc).isoformat(),
              "type": event_type, **fields}
        self.events.append(ev)
        if self.path:
            with open(self.path, "a", encoding="utf-8") as f:
                f.write(json.dumps(ev, ensure_ascii=False, default=str) + "\n")
        if self.echo:
            print(ev)
        return ev

    def by_type(self, event_type: str) -> list:
        return [e for e in self.events if e["type"] == event_type]
