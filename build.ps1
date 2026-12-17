# Seawolf II NES port - build script (Stage 2).
#
# Compiles every .c under src/ with the bundled GBDK (lcc -mmos6502:nes),
# links with -Wl-j -Wl-m (so .noi + .map are produced for the test harness),
# patches the iNES header to vertical mirroring, then fails loudly on:
#   - lcc error / missing ROM
#   - ROM larger than 64 KiB PRG (mapper 30: fixed bank + switchable banks)
#   - DATA/BSS reaching or passing $0800 (2 KiB internal RAM budget)
#   - missing .noi symbols the smoke test needs
# Prints ROM size, free RAM and the key symbol addresses.
$ErrorActionPreference = 'Stop'
# Cross-process build lock: parallel subagents may invoke this script at the
# same time.  The mutex is released when the process exits (also on error).
$buildMutex = New-Object System.Threading.Mutex($false, 'Seawolf2Build')
[void]$buildMutex.WaitOne()
$root = Resolve-Path (Join-Path $PSScriptRoot '.')
$lcc  = Join-Path $root 'gbdk\bin\lcc.exe'
$out  = Join-Path $root 'roms'
New-Item -ItemType Directory -Force -Path $out | Out-Null

$rom = Join-Path $out 'seawolf2.nes'
Get-ChildItem $out -Filter 'seawolf2.*' -ErrorAction SilentlyContinue | Remove-Item -Force

# ---- sources: everything under src/ (recursively) ----
# The generated scene tables (gfx_display_*) are ~8 KiB of const data; the
# fixed bank ($C000-$FFFF) would overflow, so they are compiled into the
# switchable bank 1 (GBDK -Wf-bo1) and read under SWITCH_ROM(1) (see
# src/nes/nes_display.c).  The title boat/wake art families and their
# runtime (gfx_titlefams.c, title_fams.c: ~1.3 KiB) live in bank 2
# (-Wf-bo2), read under SWITCH_ROM(2) in the title frame path.  Everything
# else links into the fixed bank.
$bank2Names = @('gfx_titlefams.c', 'title_fams.c')
$allSrcs = Get-ChildItem (Join-Path $root 'src') -Recurse -Filter '*.c' |
           Sort-Object FullName
$bankSrcs = @($allSrcs | Where-Object { $_.Name -like 'gfx_display_*' })
$bank2Srcs = @($allSrcs | Where-Object { $bank2Names -contains $_.Name })
$srcs = @($allSrcs | Where-Object { $_.Name -notlike 'gfx_display_*' -and
                                   $bank2Names -notcontains $_.Name } |
          ForEach-Object { $_.FullName })
$bankRels = @()
$nbank1 = 0
if ($bankSrcs.Count -gt 0) {
    $bankDir = Join-Path $root 'build\bank1'
    New-Item -ItemType Directory -Force -Path $bankDir | Out-Null
    Get-ChildItem $bankDir -Filter '*.rel' -ErrorAction SilentlyContinue |
        Remove-Item -Force
    foreach ($f in $bankSrcs) {
        $rel = Join-Path $bankDir ($f.BaseName + '.rel')
        Write-Host ("bank1: {0}" -f $f.Name)
        & $lcc -mmos6502:nes -Wf-bo1 -c -o $rel $f.FullName
        if ($LASTEXITCODE -ne 0) { throw "lcc bank1 failed for $($f.Name)" }
        $bankRels += $rel
        $nbank1++
    }
}
if ($bank2Srcs.Count -gt 0) {
    $bank2Dir = Join-Path $root 'build\bank2'
    New-Item -ItemType Directory -Force -Path $bank2Dir | Out-Null
    Get-ChildItem $bank2Dir -Filter '*.rel' -ErrorAction SilentlyContinue |
        Remove-Item -Force
    foreach ($f in $bank2Srcs) {
        $rel = Join-Path $bank2Dir ($f.BaseName + '.rel')
        Write-Host ("bank2: {0}" -f $f.Name)
        & $lcc -mmos6502:nes -Wf-bo2 -c -o $rel $f.FullName
        if ($LASTEXITCODE -ne 0) { throw "lcc bank2 failed for $($f.Name)" }
        $bankRels += $rel
    }
}
if (-not $srcs) { throw 'no .c sources under src/' }
Write-Host ("lcc: {0}" -f $lcc)
Write-Host ("sources: {0} (+{1} bank1, +{2} bank2)" -f $srcs.Count, $nbank1, $bank2Srcs.Count)

# ---- Stage 5: own NMI handler (hand-written asm, assembled with sdas6500)
# Installed at the NMI vector after linking (see below).  -g makes undefined
# symbols (the C globals it references) external for the linker.
$nmiSrc = Join-Path $root 'src\nes\nes_nmi.s'
$nmiRel = Join-Path $root 'build\seawolf2_nmi.rel'
if (-not (Test-Path $nmiSrc)) { throw "missing $nmiSrc" }
& (Join-Path $root 'gbdk\bin\sdas6500.exe') -g -o $nmiRel $nmiSrc
if ($LASTEXITCODE -ne 0) { throw "sdas6500 failed for nes_nmi.s" }
$bankRels += $nmiRel

& $lcc -mmos6502:nes -Wl-j -Wl-m -o $rom @srcs @bankRels
if ($LASTEXITCODE -ne 0) { throw "lcc failed with exit code $LASTEXITCODE" }
if (-not (Test-Path $rom)) { throw 'lcc produced no ROM' }

# ---- header: vertical mirroring (mapper 30 keeps its number) ----
& python (Join-Path $root 'tools\patch_nes_header.py') $rom
if ($LASTEXITCODE -ne 0) { throw "patch_nes_header failed with exit code $LASTEXITCODE" }

# ---- Stage 5: install the own NMI handler at $FFFA ----
# GBDK's crt0 NMI ($C1F0 in the Stage 4 build) is replaced by
# nes_nmi_isr (src/nes/nes_nmi.s): OAM DMA on demand, palette upload,
# HUD dirty-tile drain, scene flood-fill drain, sys_time++.  The old
# vector values are checked first so a GBDK change or a link overlap
# into the vector page fails loudly instead of silently.
$noiEarly = Join-Path $out 'seawolf2.noi'
$nmiMatch = $null
if (Test-Path $noiEarly) {
    $nmiMatch = Select-String -Path $noiEarly -Pattern '(?m)^DEF\s+_nes_nmi_isr\s+0x([0-9A-Fa-f]+)'
}
if (-not $nmiMatch) { throw 'symbol _nes_nmi_isr not found in .noi - cannot install NMI vector' }
$nmiAddr = [Convert]::ToUInt32($nmiMatch.Matches[0].Groups[1].Value, 16)
if ($nmiAddr -lt 0xC000 -or $nmiAddr -ge 0x10000) {
    throw "_nes_nmi_isr at 0x{0:X4} outside the fixed bank" -f $nmiAddr
}
$bytes = [System.IO.File]::ReadAllBytes($rom)
$vecOff = $bytes.Length - 6                 # $FFFA: NMI lo/hi
$oldNmi = [int]$bytes[$vecOff] + ([int]$bytes[$vecOff + 1] * 256)
$oldRst = [int]$bytes[$bytes.Length - 4] + ([int]$bytes[$bytes.Length - 3] * 256)  # $FFFC
if ($oldNmi -ne 0xC1F0 -or $oldRst -ne 0xC39A) {
    throw ('unexpected vectors (NMI ${0:X4}, RESET ${1:X4}); expected GBDK defaults $C1F0/$C39A ' +
           '- link overlap or GBDK change?') -f $oldNmi, $oldRst
}
$bytes[$vecOff]     = [byte]($nmiAddr -band 0xFF)
$bytes[$vecOff + 1] = [byte](($nmiAddr -shr 8) -band 0xFF)
[System.IO.File]::WriteAllBytes($rom, $bytes)
Write-Host ('NMI vector: {0:X4} -> {1:X4} (_nes_nmi_isr)' -f $oldNmi, $nmiAddr)

# ---- ROM size: PRG must fit 64 KiB (file = 16-byte header + PRG).
# Mapper 30 UNROM-style: fixed 16 KiB bank at $C000 + switchable 16 KiB
# banks at $8000; the generated scene tables live in the switchable bank
# (build compiles gfx_display_* with -Wf-bo1, nes_display.c reads them
# under SWITCH_ROM(1)).  Bank switching verified in MesenCE-MCP 2026-12-16. ----
$size = (Get-Item $rom).Length
$prg = $size - 16
if ($size -gt 65552) { throw "ROM too large: $size bytes (PRG $prg > 65536)" }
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
# fixed-bank guard: unbanked code must stay inside the $C000-$FFFF bank
if ($ce -gt 0x10000) { throw ('fixed-bank overflow: _CODE end {0:X4} > 10000' -f $ce) }
# switchable-bank guards: each 16 KiB bank area must fit its window
foreach ($n in '_CODE_1', '_CODE_2') {
    $r = MapRange $n
    if (-not $r) { throw "could not parse $n from .map" }
    Write-Host ('{0} {1:X8} ({2} bytes, free {3})' -f $n, $r[0], $r[1], (0x4000 - $r[1]))
    if ($r[1] -gt 0x4000) { throw ('{0} overflow: {1} bytes > 16384' -f $n, $r[1]) }
}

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
foreach ($s in '_main', '_game_frames', '_platform_boot', '_game_render', '_game_input_sample', '_sw_st', '_sw_os') {
    if ($noi -match "(?m)^DEF\s+$s\s+0x([0-9A-Fa-f]+)") {
        $syms[$s] = [Convert]::ToUInt32($Matches[1], 16)
    }
    else { throw "missing .noi symbol: $s" }
}
foreach ($k in ($syms.Keys | Sort-Object)) { Write-Host ('  {0} = 0x{1:X4}' -f $k, $syms[$k]) }
Write-Host ".noi: $noiPath"
Write-Host ".map: $mapPath"
$buildMutex.ReleaseMutex()
Write-Host 'BUILD OK'