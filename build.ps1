# Builds Vapecord (with the PWP Swapper add-on) and optionally installs it into Azahar.
#   .\build.ps1            build only
#   .\build.ps1 -Install   build, then copy into Azahar's plugin folder
#   .\build.ps1 -Clean     clean first
param([switch]$Install, [switch]$Clean,
    [ValidateSet('0004000000086200','0004000000086300','0004000000086400','0004000000086500',
                 '0004000000198D00','0004000000198E00','0004000000198F00','0004000000199000',
                 '00040000004C5700')]
    [string]$TitleId = '0004000000198F00')
$ErrorActionPreference = 'Stop'

$root    = $PSScriptRoot
$bash    = 'C:\devkitPro\msys2\usr\bin\bash.exe'
$plugins = "$env:APPDATA\Azahar\sdmc\luma\plugins\$TitleId"
$python = (Get-Command python.exe).Source
if (Test-Path 'C:\Program Files\Git\cmd\git.exe') { $env:Path = "C:\Program Files\Git\cmd;$env:Path" }
& $python "$root\tools\prepare.py"
if ($LASTEXITCODE -ne 0) { throw 'Failed to prepare Vapecord' }

# devkitPro's make can't cope with the space in "PWP Swapper", so build through drive P:.
if (-not (Test-Path 'P:\')) { subst P: "$root" }
& $python -c "import os,sys; sys.exit(not os.path.samefile(sys.argv[1], 'P:/'))" "$root"
if ($LASTEXITCODE -ne 0) { throw 'Drive P: must point to this project.' }

$env:DEVKITPRO = '/opt/devkitpro'
$env:DEVKITARM = '/opt/devkitpro/devkitARM'
$cleanCmd = if ($Clean) { 'make clean >/dev/null &&' } else { '' }
Push-Location "$root\Vapecord"
try {
    & $python tools/localization/json_to_bin.py > $null
    if ($LASTEXITCODE -ne 0) { throw 'Language build failed' }
} finally { Pop-Location }
& $bash -lc "export PATH=/opt/devkitpro/tools/bin:/opt/devkitpro/devkitARM/bin:`$PATH; cd /p/Vapecord && $cleanCmd make DEVMODE=0 -j8 2>&1 | grep -v -E 'Error 127|Error 2|couldn.t open: .*plgInfo|Vapecord_Public.3gx\]'"
# The Makefile's own 3gxtool step fails under MSYS (error 127), so make always "fails" at
# the very end. Judge success by whether the .elf is fresh, then package it here instead.
$elf = Get-Item 'P:\Vapecord\Vapecord_Public.elf' -ErrorAction SilentlyContinue
$newest = Get-ChildItem P:\Vapecord\src, P:\Vapecord\include -Recurse -File | Sort-Object LastWriteTime -Descending | Select-Object -First 1
if (-not $elf -or $elf.LastWriteTime -lt $newest.LastWriteTime) { throw "compile failed (see errors above)" }

Push-Location P:\Vapecord
& C:\devkitPro\tools\bin\3gxtool.exe -s -d Vapecord_Public.elf Vapecord-ACNL-Plugin.plgInfo Vapecord_Public.3gx
Pop-Location
if ($LASTEXITCODE -ne 0) { throw "3gxtool failed" }
Write-Host "Built $root\Vapecord\Vapecord_Public.3gx"

if ($Install) {
    New-Item -ItemType Directory -Force -Path $plugins | Out-Null
    $backup = "$plugins\Vapecord_Public.3gx.official"
    if ((Test-Path "$plugins\Vapecord_Public.3gx") -and !(Test-Path $backup)) {
        Copy-Item "$plugins\Vapecord_Public.3gx" $backup
    }
    Copy-Item "$root\Vapecord\Vapecord_Public.3gx" "$plugins\Vapecord_Public.3gx" -Force
    Write-Host "Installed into Azahar"
}
