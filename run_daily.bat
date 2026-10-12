@echo off
REM Ejecuta un ciclo diario del paper simulado (cartera C) y registra la salida en logs\daily_run.log
cd /d "C:\Users\dvill\OneDrive\Escritorio\Archivos David\Proyectos\Trading Agent\quant-trading"
"C:\Users\dvill\anaconda3\envs\quant\python.exe" run_daily.py >> "logs\daily_run.log" 2>&1
