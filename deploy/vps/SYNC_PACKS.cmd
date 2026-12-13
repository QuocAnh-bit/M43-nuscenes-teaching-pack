@echo off
rem Dong bo bo de len VPS va cap nhat code, chi hoi mat khau root 1 lan.
rem  - Cat 3 bo thua (2, pack_20261206_180323, pack_20261206_180652) vao data_pack/packs_luu_tru (khong xoa)
rem  - Chep 3 bo moi Bai1-3 (~900 MB) + ten hien thi (LABEL.txt) cua moi bo
rem  - git pull + build lai container
rem Dung: deploy\vps\SYNC_PACKS.cmd 180.93.39.94
if "%~1"=="" (echo Thieu IP. Vi du: deploy\vps\SYNC_PACKS.cmd 180.93.39.94 & exit /b 1)
cd /d "%~dp0..\.."
echo Dang chep khoang 900 MB len %~1 ... (nhap mat khau root khi duoc hoi)
%SystemRoot%\System32\tar.exe -czf - data_pack/packs/Bai1_LamQuen data_pack/packs/Bai2_DongNguoi data_pack/packs/Bai3_BaiDoXe data_pack/packs/qq/LABEL.txt data_pack/packs/B_DEMO/LABEL.txt data_pack/packs/Demo_6Cam_Full/LABEL.txt | ssh root@%~1 "set -e; cd /opt/boxcoach3d; mkdir -p data_pack/packs_luu_tru; for p in 2 pack_20261206_180323 pack_20261206_180652; do if [ -d data_pack/packs/$p ]; then mv data_pack/packs/$p data_pack/packs_luu_tru/; fi; done; tar -xzf - -C /opt/boxcoach3d; git pull; docker compose -f deploy/vps/docker-compose.vps.yml --env-file deploy/vps/.env up -d --build; echo; echo Bo de tren VPS:; ls data_pack/packs"
if not "%ERRORLEVEL%"=="0" (echo LOI khi dong bo. Chup man hinh loi gui lai. & exit /b 1)
echo XONG. Mo https://180-93-39-94.sslip.io va bam Ctrl+F5.
