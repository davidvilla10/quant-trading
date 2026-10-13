@echo off
REM Panel de escritorio de la Cartera C
pushd "C:\Users\dvill\OneDrive\Escritorio\Archivos David\Proyectos\Trading Agent\quant-trading"
"C:\Users\dvill\anaconda3\envs\quant\python.exe" dashboard.py
if errorlevel 1 pause
popd
