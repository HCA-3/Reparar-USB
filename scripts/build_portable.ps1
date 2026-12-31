# Script de compilacion portable en UNA SOLA CARPETA ejecutable (doble clic con UAC Admin)
# Uso: .\scripts\build_portable.ps1

$ErrorActionPreference = "Stop"

$ProjectRoot = Split-Path -Parent $PSScriptRoot
$VenvPython = Join-Path $ProjectRoot ".venv\Scripts\python.exe"
$EntryPoint = Join-Path $ProjectRoot "src\reparar_usb\main.py"
$DistRoot = Join-Path $ProjectRoot "RepararUSB_Ejecutable"
$BuildTemp = Join-Path $ProjectRoot "build"

if (-not (Test-Path $VenvPython)) {
    throw "No se encontro el entorno virtual en $VenvPython. Ejecute: py -3.11 -m venv .venv"
}

$RunningProc = Get-Process -Name "RepararUSB" -ErrorAction SilentlyContinue
if ($RunningProc) {
    throw "RepararUSB.exe esta abierto actualmente (PID: $($RunningProc.Id -join ', ')). Cierra la ventana de Reparar-USB y vuelve a ejecutar este script para actualizar el ejecutable sin perder la carpeta data/."
}

Write-Host "=== Limpiando binarios anteriores (preservando data/ del usuario) ===" -ForegroundColor Cyan
$OldExe = Join-Path $DistRoot "RepararUSB.exe"
$OldInternal = Join-Path $DistRoot "_internal"
if (Test-Path $OldExe) { Remove-Item -Force $OldExe }
if (Test-Path $OldInternal) { Remove-Item -Recurse -Force $OldInternal }
if (Test-Path $BuildTemp) { Remove-Item -Recurse -Force $BuildTemp }
New-Item -ItemType Directory -Force -Path $DistRoot | Out-Null

Write-Host "=== Compilando RepararUSB.exe (carpeta portable unica + permisos Administrador UAC) ===" -ForegroundColor Cyan
$AssetsDir = Join-Path $ProjectRoot "src\reparar_usb\assets"
$IconFile = Join-Path $AssetsDir "logo_hca3.ico"

& $VenvPython -m PyInstaller `
    --noconfirm `
    --clean `
    --onedir `
    --windowed `
    --uac-admin `
    --name "RepararUSB" `
    --icon $IconFile `
    --add-data "$AssetsDir;reparar_usb/assets" `
    --paths (Join-Path $ProjectRoot "src") `
    --distpath $DistRoot `
    --workpath $BuildTemp `
    --exclude-module PySide6.QtWebEngine `
    --exclude-module PySide6.QtWebEngineCore `
    --exclude-module PySide6.QtWebEngineWidgets `
    --exclude-module PySide6.QtQml `
    --exclude-module PySide6.QtQuick `
    --exclude-module PySide6.QtQuickWidgets `
    --exclude-module PySide6.QtMultimedia `
    --exclude-module PySide6.QtMultimediaWidgets `
    --exclude-module PySide6.Qt3DCore `
    --exclude-module PySide6.Qt3DRender `
    --exclude-module PySide6.QtPdf `
    --exclude-module PySide6.QtSql `
    --exclude-module PySide6.QtNetwork `
    --exclude-module PySide6.QtCharts `
    --exclude-module PySide6.QtBluetooth `
    --exclude-module PySide6.QtPositioning `
    --exclude-module PySide6.QtSensors `
    --exclude-module PySide6.QtSerialPort `
    --exclude-module PySide6.QtTest `
    $EntryPoint

if ($LASTEXITCODE -ne 0) {
    throw "PyInstaller fallo con codigo $LASTEXITCODE"
}

# Aplanar para que RepararUSB_Ejecutable contenga directamente RepararUSB.exe + _internal/
$InnerDir = Join-Path $DistRoot "RepararUSB"
if (Test-Path $InnerDir) {
    Get-ChildItem -Path $InnerDir -Force | Move-Item -Destination $DistRoot -Force
    Remove-Item -Recurse -Force $InnerDir
}

# Crear carpeta data/ inicial dentro de la carpeta ejecutable para portabilidad total
New-Item -ItemType Directory -Force -Path (Join-Path $DistRoot "data") | Out-Null

# Limpiar temporales de compilacion
if (Test-Path $BuildTemp) { Remove-Item -Recurse -Force $BuildTemp }
Get-ChildItem -Path $ProjectRoot -Filter "*.spec" | Remove-Item -Force -ErrorAction SilentlyContinue

$ExePath = Join-Path $DistRoot "RepararUSB.exe"
$TotalMB = [math]::Round(((Get-ChildItem -Recurse $DistRoot | Measure-Object -Property Length -Sum).Sum / 1MB), 2)
Write-Host ""
Write-Host "=== COMPILACION EXITOSA ===" -ForegroundColor Green
Write-Host "Carpeta ejecutable unica: $DistRoot"
Write-Host "Ejecutable doble clic:    $ExePath"
Write-Host "Tamano total de carpeta:  $TotalMB MB"
