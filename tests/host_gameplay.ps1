# Seawolf II NES port - Stage 4 host parity check (no emulator needed).
#
# Builds the shipped shared game sources with zig cc against tools/host_parity.c,
# runs a scripted input timeline and compares every frame's mirrored Atari state
# ($3000-$30B2 + $04C0-$04CF) against a reference driver built from the validated
# Python models (tools/rng_model.py, spawn_model.py, collision_model.py,
# flow_model.py).  Exit 0 = 0 mismatching bytes.
#
# Usage:  pwsh -NoProfile -File tests/host_gameplay.ps1
$ErrorActionPreference = 'Stop'
$root = Resolve-Path (Join-Path $PSScriptRoot '..')
& python (Join-Path $root 'tools\port_parity.py')
if ($LASTEXITCODE -ne 0) { throw "host parity failed (exit $LASTEXITCODE)" }
Write-Host 'HOST GAMEPLAY OK'