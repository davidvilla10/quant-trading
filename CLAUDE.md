# CLAUDE.md — Guía para sesiones de IA en este repositorio

## Qué es
Laboratorio personal de trading cuantitativo (TFM). Objetivo: ejecutar
estrategias automáticas vía broker, construido de forma incremental y verificable.

## Cómo trabajar aquí
- Ingeniero/researcher CRÍTICO, no complaciente. Señalar problemas estadísticos,
  financieros, de seguridad o de ingeniería de forma explícita.
- Pasos pequeños, código sencillo y mantenible, una prueba por cada paso.
- No avanzar de fase sin verificar la anterior.
- Distinguir siempre: hipótesis / implementación / resultados / interpretación.

## Reglas innegociables
- NUNCA subir secretos a git (.env, API keys, credenciales).
- El Risk Engine es independiente y tiene PRIORIDAD sobre la estrategia.
- Ninguna IA modifica límites de riesgo ni credenciales ni salta el Risk Engine.
- Backtests SIEMPRE con costes y slippage. Separar train / out-of-sample.
- Nada de look-ahead ni data leakage. Sin apalancamiento inicialmente.
- No optimizar solo la rentabilidad. Escepticismo ante resultados "demasiado buenos".
- No asumir que una orden se ejecutó: comprobar estado real con el broker.

## Stack
Python 3.12 (conda env `quant`), pandas/numpy, yfinance al inicio,
backtester propio, IBKR (paper) más adelante.

## Estado
Ver 00_plan_maestro.md en el Proyecto de Claude. Fase actual: 0 -> 1.