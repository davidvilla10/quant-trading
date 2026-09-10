# quant-trading

Laboratorio personal de trading cuantitativo automatizado (TFM). Proyecto
incremental y verificable: ejecutar estrategias basadas en reglas, con
backtesting riguroso y gestión del riesgo, antes de arriesgar dinero real.

> Aviso de riesgo: el trading conlleva riesgo de pérdida. Una estrategia
> rentable en backtest puede fracasar en real. Este proyecto prioriza la
> robustez y el control del riesgo, no maximizar la rentabilidad histórica.

## Flujo del sistema
DATOS -> ESTRATEGIA -> SEÑAL -> RISK ENGINE -> EJECUCIÓN -> BROKER -> MONITORIZACIÓN -> LOGS/INFORMES

## Estructura
- config/ : configuración (sin secretos)
- data/raw, data/processed : datos de mercado (no versionados)
- strategies/ : lógica de estrategias
- backtests/ : motor y resultados de backtesting
- risk/ : Risk Engine (independiente, con prioridad sobre la estrategia)
- execution/ : envío y control de órdenes
- reports/ : informes y métricas generados
- notebooks/ : investigación exploratoria
- tests/ : pruebas
- logs/ : registros de ejecución (no versionados)

## Puesta en marcha
    conda create -n quant python=3.12 -y
    conda activate quant
    pip install -r requirements.txt
    copy .env.example .env   (y rellena tus credenciales; .env nunca se sube)

## Seguridad
Los secretos (API keys, credenciales de broker) van en .env, ignorado por git.
El Risk Engine tiene prioridad sobre cualquier estrategia o capa de IA.

## Estado
Fase 0 (entorno + repositorio). Siguiente: Fase 1 — datos de mercado.