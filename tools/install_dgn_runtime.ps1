$ErrorActionPreference = 'Stop'
$repoRoot = Split-Path -Parent $PSScriptRoot
$runtimeRoot = Join-Path $repoRoot '.cadkit-venv'
& py -3 -m venv $runtimeRoot
if ($LASTEXITCODE -ne 0) { throw 'Python 3 (64 Bit, 3.10 oder neuer) muss installiert sein.' }
$runtimePython = Join-Path $runtimeRoot 'Scripts\python.exe'
& $runtimePython -m pip install --only-binary=:all: -r (Join-Path $repoRoot 'requirements-dgn.txt')
if ($LASTEXITCODE -ne 0) { throw 'Installation der freien DGN-Bibliotheken fehlgeschlagen.' }
& $runtimePython -c "import cadkit, ezdgn, olefile; print('DGN runtime ready: cadkit', cadkit.__version__)"
if ($LASTEXITCODE -ne 0) { throw 'DGN-Python-Umgebung konnte nicht geladen werden.' }
