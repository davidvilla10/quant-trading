"""Chequeo SOLO LECTURA: resuelve los UCITS por ISIN y muestra el nombre para
VERIFICAR que es el fondo correcto. Requiere TWS abierto en Paper. No opera.
"""
import os

import yaml
from dotenv import load_dotenv

from execution.ibkr_broker import IBKRBroker

load_dotenv()
HOST = os.getenv("IBKR_HOST", "127.0.0.1")
PORT = int(os.getenv("IBKR_PORT", "7497"))
CID = int(os.getenv("IBKR_CLIENT_ID", "1"))

mapping = yaml.safe_load(open("config/execution_map.yaml", encoding="utf-8"))["execution"]

broker = IBKRBroker(host=HOST, port=PORT, client_id=CID, readonly=True)
if not broker.connect():
    print("No se pudo conectar. TWS abierto en Paper con API activada?")
    raise SystemExit(1)
print(f"Conectado a {broker.managed_accounts()}\n")
print(f"{'US':4} {'ticker':7} {'ccy':4} {'bolsa':8} nombre (VERIFICAR)")
try:
    for us, info in mapping.items():
        d = broker.details_by_isin(info["isin"], info.get("currency", "USD"))
        if d["ok"]:
            print(f"{us:4} {d['symbol']:7} {d['currency']:4} {str(d['primaryExchange']):8} {d['longName']}")
        else:
            print(f"{us:4} {'--':7} ->   {d['error']}  (ISIN {info['isin']})")
        broker.ib.sleep(0.3)
finally:
    broker.disconnect()
    print("\nDesconectado.")
