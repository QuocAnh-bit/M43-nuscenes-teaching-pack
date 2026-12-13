# Chay tren may Windows (thu muc goc repo): dong goi du lieu can cho VPS thanh 1 file.
# Ket qua: ..\boxcoach3d_data.tar.gz  (data_pack + bai mau + nuScenes-mini cho Hanh trinh 3D, khoang 6 GB)
$ErrorActionPreference = 'Stop'
Set-Location (Join-Path $PSScriptRoot '..\..')
$demo = '..\M43-Test-Kit-Mentor\3_Bai_Nop_Hoc_Vien_Test'
if (Test-Path demo_samples) { Remove-Item -Recurse -Force demo_samples }
New-Item -ItemType Directory demo_samples | Out-Null
if (Test-Path $demo) { Copy-Item "$demo\*" demo_samples\ }
tar -czf ..\boxcoach3d_data.tar.gz data_pack demo_samples data\nuScenes-mini
Remove-Item -Recurse -Force demo_samples
Get-Item ..\boxcoach3d_data.tar.gz | Select-Object FullName, @{n='MB';e={[math]::Round($_.Length/1MB)}}
