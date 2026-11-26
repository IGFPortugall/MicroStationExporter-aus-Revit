$ErrorActionPreference = 'Stop'
$repoRoot = Split-Path -Parent $PSScriptRoot
$runtimeRoot = Join-Path $repoRoot '.cadkit-venv'
$runtimePython = Join-Path $runtimeRoot 'Scripts\python.exe'
if (-not (Test-Path -LiteralPath $runtimePython)) {
    & py -3 -m venv $runtimeRoot
    if ($LASTEXITCODE -ne 0) { throw 'Python 3 (64 Bit, 3.11 oder neuer) muss installiert sein.' }
}
& $runtimePython -m pip install --only-binary=:all: -r (Join-Path $repoRoot 'requirements-ifc-test.txt')
if ($LASTEXITCODE -ne 0) { throw 'Installation der freien IFC-Testbibliotheken fehlgeschlagen.' }
& $runtimePython -c "import ifcopenshell, OCP, cadkit; print('IFC runtime ready:', ifcopenshell.version, OCP.__version__)"
if ($LASTEXITCODE -ne 0) { throw 'IFC-Python-Umgebung konnte nicht geladen werden.' }
