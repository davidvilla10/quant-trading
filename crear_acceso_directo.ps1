# Crea un acceso directo "Cartera C" en el Escritorio que abre el panel.
# Uso (una sola vez): clic derecho > "Ejecutar con PowerShell", o:
#   powershell -ExecutionPolicy Bypass -File .\crear_acceso_directo.ps1
$ErrorActionPreference = "Stop"
$repo = Split-Path -Parent $MyInvocation.MyCommand.Path
$bat  = Join-Path $repo "Panel Cartera.bat"
$desktop = [Environment]::GetFolderPath("Desktop")
$lnk = Join-Path $desktop "Cartera C.lnk"
$ws = New-Object -ComObject WScript.Shell
$sc = $ws.CreateShortcut($lnk)
$sc.TargetPath = $bat
$sc.WorkingDirectory = $repo
$sc.WindowStyle = 7   # minimizar la consola
$sc.IconLocation = "C:\Users\dvill\anaconda3\envs\quant\pythonw.exe,0"
$sc.Description = "Panel de la Cartera C (lanzar proceso diario y ver cartera)"
$sc.Save()
Write-Host "Acceso directo creado en el Escritorio: Cartera C" -ForegroundColor Green
