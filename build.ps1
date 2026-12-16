# Seawolf II NES port - build script (Stage 2).
#
# Compiles every .c under src/ with the bundled GBDK (lcc -mmos6502:nes),
# links with -Wl-j -Wl-m (so .noi + .map are produced for the test harness),
# patches the iNES header to vertical mirroring, then fails loudly on:
#   - lcc error / missing ROM
#   - ROM larger than 32 KiB PRG (mapper 30 / UNROM-512 has no banking)
#   - DATA/BSS reaching or passing $0800 (2 KiB internal RAM budget)
#   - missing .noi symbols the smoke test needs
# Prints ROM size, free RAM and the key symbol addresses.
$ErrorActionPreference = 'Stop'
$root = Resolve-Path (Join-Path $PSScriptRoot '.')
$lcc  = Join-Path $root 'gbdk\bin\lcc.exe'
$out  = Join-Path $root 'roms'
New-Item -ItemType Directory -Force -Path $out | Out-Null

$rom = Join-Path $out 'seawolf2.nes'
Get-ChildItem $out -Filter 'seawolf2.*' -ErrorAction SilentlyContinue | Remove-Item -Force

# ---- sources: everything under src/ (recursively) ----
$srcs = Get-ChildItem (Join-Path $root 'src') -Recurse -Filter '*.c' |
        Sort-Object FullName | ForEach-Object { $_.FullName }
if (-not $srcs) { throw 'no .c sources under src/' }
Write-Host ("lcc: {0}" -f $lcc)
Write-Host ("sources: {0}" -f ($srcs.Count))

& $lcc -mmos6502:nes -Wl-j -Wl-m -o $rom @srcs
if ($LASTEXITCODE -ne 0) { throw "lcc failed with exit code $LASTEXITCODE" }
if (-not (Test-Path $rom)) { throw 'lcc produced no ROM' }

# ---- header: vertical mirroring (mapper 30 keeps its number) ----
& python (Join-Path $root 'tools\patch_nes_header.py') $rom
if ($LASTEXITCODE -ne 0) { throw "patch_nes_header failed with exit code $LASTEXITCODE" }

# ---- ROM size: PRG must fit 32 KiB (file = 16-byte header + PRG) ----
$size = (Get-Item $rom).Length
$prg = $size - 16
if ($size -gt 32784) { throw "ROM too large: $size bytes (PRG $prg > 32768)" }
Write-Host ("ROM {0}  {1} bytes (PRG {2})" -f $rom, $size, $prg)

# ---- .map checks: RAM budget + code size ----
$mapPath = Join-Path $out 'seawolf2.map'
$map = Get-Content $mapPath -Raw
function MapRange([string]$name) {
    if ($map -match "(?m)^$name\s+([0-9A-F]{8})\s+([0-9A-F]{8})") {
        , @([Convert]::ToUInt32($Matches[1], 16), [Convert]::ToUInt32($Matches[2], 16))
    }
}
$code = MapRange '_CODE'
if (-not $code) { throw 'could not parse _CODE from .map' }
$cs = $code[0]; $ce = $code[0] + $code[1]
Write-Host ('_CODE {0:X4}-{1:X4} ({2} bytes)' -f $cs, ($ce - 1), $code[1])

$ramEnd = 0
foreach ($n in '_DATA', '_BSS') {
    $r = MapRange $n
    if ($r) {
        $ramEnd = [Math]::Max($ramEnd, $r[0] + $r[1])
        Write-Host ('{0} {1:X4} +{2} -> {3:X4}' -f $n, $r[0], $r[1], ($r[0] + $r[1]))
    }
}
if ($ramEnd -ge 0x0800) { throw ('RAM overflow: DATA/BSS end {0:X4} >= 0800' -f $ramEnd) }
Write-Host ('free internal RAM: {0} bytes (of 2048)' -f (0x0800 - $ramEnd))

# ---- .noi symbols the smoke test reads ----
$noiPath = Join-Path $out 'seawolf2.noi'
$noi = Get-Content $noiPath -Raw
$syms = @{}
foreach ($s in '_main', '_game_frames', '_platform_boot', '_nes_input_poll') {
    if ($noi -match "(?m)^DEF\s+$s\s+0x([0-9A-Fa-f]+)") {
        $syms[$s] = [Convert]::ToUInt32($Matches[1], 16)
    }
    else { throw "missing .noi symbol: $s" }
}
foreach ($k in ($syms.Keys | Sort-Object)) { Write-Host ('  {0} = 0x{1:X4}' -f $k, $syms[$k]) }
Write-Host ".noi: $noiPath"
Write-Host ".map: $mapPath"
Write-Host 'BUILD OK'