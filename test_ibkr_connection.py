"""Test de conexion de SOLO LECTURA con IBKR paper (via ib_async).

Requisitos: TWS abierto en modo Paper con la API activada (puerto 7497).
Lee host/puerto/clientId de .env. NO envia ninguna orden.
"""
import os

from dotenv import load_dotenv

from execution.ibkr_broker import IBKRBroker

load_dotenv()
host = os.getenv("IBKR_HOST", "127.0.0.1")
port = int(os.getenv("IBKR_PORT", "7497"))
cid = int(os.getenv("IBKR_CLIENT_ID", "1"))

print(f"Conectando a IBKR {host}:{port} (clientId={cid}, solo lectura)...")
broker = IBKRBroker(host=host, port=port, client_id=cid, readonly=True)
try:
    if not broker.connect():
        print("ERROR: no se pudo conectar. Revisa que TWS este abierto (modo Paper) y la API activada.")
        raise SystemExit(1)
    print("Conectado OK.\n")
    print("Cuentas gestionadas:", broker.managed_accounts())
    print("\nResumen de cuenta:")
    for k, v in broker.account_summary().items():
        print(f"  {k}: {v}")
    pos = broker.get_positions()
    print("\nPosiciones:", pos if pos else "(ninguna, cuenta paper recien creada)")
    print("\n>>> Conexion de solo lectura verificada. Nada se ha enviado. <<<")
finally:
    broker.disconnect()
    print("Desconectado.")
