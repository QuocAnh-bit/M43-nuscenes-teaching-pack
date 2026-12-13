# BoxCoach3D: mo link cong khai bang Cloudflare Tunnel (mien phi), co ma truy cap.
# Chay: powershell -ExecutionPolicy Bypass -File deploy\tunnel\MO_LINK_CONG_KHAI.ps1
# Tat: dong cua so nay (Ctrl+C) -> tat ca Studio lan tunnel.
$ErrorActionPreference = 'Stop'
$repo = (Resolve-Path (Join-Path $PSScriptRoot '..\..')).Path
$cf = (Get-Command cloudflared -ErrorAction SilentlyContinue).Source
if (-not $cf) { foreach ($p in "$env:ProgramFiles\cloudflared\cloudflared.exe", "${env:ProgramFiles(x86)}\cloudflared\cloudflared.exe") { if (Test-Path $p) { $cf = $p } } }
if (-not $cf) { Write-Host 'Chua co cloudflared. Chay: winget install --id Cloudflare.cloudflared' -ForegroundColor Red; exit 1 }
if (Get-NetTCPConnection -LocalPort 8765 -State Listen -ErrorAction SilentlyContinue) { Write-Host 'Cong 8765 dang co Studio chay. Tat cua so Studio cu roi chay lai.' -ForegroundColor Red; exit 1 }

$keyFile = Join-Path $env:USERPROFILE 'boxcoach3d_ma_truy_cap.txt'
if (-not (Test-Path $keyFile)) {
  $chars = [char[]]'ABCDEFGHJKLMNPQRSTUVWXYZabcdefghijkmnpqrstuvwxyz23456789'
  $key = 'BC3D_' + (-join (1..16 | ForEach-Object { $chars | Get-Random }))
  Set-Content -Path $keyFile -Value $key -Encoding ascii
}
$key = (Get-Content $keyFile -Raw).Trim()

$log = Join-Path $env:TEMP 'boxcoach3d_tunnel.log'
Remove-Item $log -ErrorAction SilentlyContinue
$tun = Start-Process -FilePath $cf -ArgumentList @('tunnel','--no-autoupdate','--url','http://127.0.0.1:8765','--logfile',$log) -WindowStyle Hidden -PassThru
Write-Host 'Dang xin link tu Cloudflare...'
$url = $null
for ($i = 0; $i -lt 60 -and -not $url; $i++) {
  Start-Sleep -Seconds 1
  if (Test-Path $log) { $m = Select-String -Path $log -Pattern 'https://[a-z0-9-]+\.trycloudflare\.com' | Select-Object -First 1; if ($m) { $url = $m.Matches[0].Value } }
}
if (-not $url) { Stop-Process -Id $tun.Id -ErrorAction SilentlyContinue; Write-Host "Khong lay duoc link. Xem log: $log" -ForegroundColor Red; exit 1 }
$hostName = ([uri]$url).Host
Write-Host ''
Write-Host "  LINK NOP BAI : $url" -ForegroundColor Green
Write-Host "  MA TRUY CAP  : $key   (luu o $keyFile)" -ForegroundColor Green
Write-Host '  Giu cua so nay mo; may khong duoc ngu. Ctrl+C de tat.'
Write-Host ''
Set-Content -Path (Join-Path $env:USERPROFILE 'boxcoach3d_link.txt') -Value $url -Encoding ascii
$env:M43_ACCESS_KEY = $key
try {
  Set-Location $repo
  python tools\m43_studio.py --port 8765 --allowed-host $hostName --no-browser
} finally {
  Stop-Process -Id $tun.Id -ErrorAction SilentlyContinue
}
