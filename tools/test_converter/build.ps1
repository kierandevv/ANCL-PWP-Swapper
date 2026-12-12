# Run from a Visual Studio developer shell after tools/prepare.py.
$ErrorActionPreference = 'Stop'
Push-Location (Join-Path $PSScriptRoot '..\..')
try {
    New-Item -ItemType Directory -Force -Path local/build | Out-Null
    cl.exe /nologo /std:c++17 /EHsc /O2 /I Vapecord\include tools\test_converter\main.cpp plugin\PWPModel.cpp /Fo:local\build\ /Fe:tools\test_converter\convert.exe
    if ($LASTEXITCODE -ne 0) { throw 'Failed to compile converter' }
} finally {
    Pop-Location
}
