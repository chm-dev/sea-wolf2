# Build the lead-verified scroll-only feasibility variant.
# Output: build/feasibility/scroll_only.nes (+ .noi/.map)
$ErrorActionPreference = 'Stop'
$root = Resolve-Path (Join-Path $PSScriptRoot '..\..\..')
$lcc = Join-Path $root 'gbdk\bin\lcc.exe'
$src = $PSScriptRoot
$out = Join-Path $root 'build\feasibility'
New-Item -ItemType Directory -Force -Path $out | Out-Null
$rom = Join-Path $out 'scroll_only.nes'
Remove-Item (Join-Path $out 'scroll_only.*') -ErrorAction SilentlyContinue
& $lcc -mmos6502:nes -Wl-j -Wl-m -o $rom (Join-Path $src 'kernel_test.c') (Join-Path $src 'kernel.s') (Join-Path $src 'ktables.s')
if ($LASTEXITCODE -ne 0 -or -not (Test-Path $rom)) { throw "lcc failed ($LASTEXITCODE)" }
$size = (Get-Item $rom).Length
if ($size -gt 32784) { throw "ROM too large: $size" }
$map = Get-Content (Join-Path $out 'scroll_only.map') -Raw
if (-not ($map -match '(?m)^_CODE\s+([0-9A-F]{8})\s+([0-9A-F]{8})')) { throw '_CODE missing' }
$cs = [Convert]::ToUInt32($Matches[1],16); $ce = $cs + [Convert]::ToUInt32($Matches[2],16)
if ($cs -lt 0xF300 -and $ce -gt 0xF000) { throw '_CODE overlaps kernel area F000-F2FF' }
$noi = Get-Content (Join-Path $out 'scroll_only.noi') -Raw
foreach ($s in '_spike_kernel','_k_hit','_k_done','_kt_x','_spike_mode','_mark_a','_mark_b') {
    if ($noi -notmatch "(?m)^DEF\s+$s\s+0x([0-9A-Fa-f]+)") { throw "missing symbol $s" }
}
Write-Host ("ROM {0}  {1} bytes; _CODE {2:X4}-{3:X4}" -f $rom, $size, $cs, ($ce-1))
Write-Host 'BUILD OK'
