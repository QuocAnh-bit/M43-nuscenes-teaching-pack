@echo off
rem Chep du lieu len VPS kieu vua chep vua giai nen (khong luu file nen tren VPS).
rem Dung: deploy\vps\UPLOAD_DATA.cmd 1.2.3.4
if "%~1"=="" (echo Thieu IP. Vi du: deploy\vps\UPLOAD_DATA.cmd 1.2.3.4 & exit /b 1)
cd /d "%~dp0..\.."
if exist demo_samples rmdir /s /q demo_samples
mkdir demo_samples
if exist "..\M43-Test-Kit-Mentor\3_Bai_Nop_Hoc_Vien_Test" copy /y "..\M43-Test-Kit-Mentor\3_Bai_Nop_Hoc_Vien_Test\*" demo_samples\ >nul
echo Dang chep khoang 7 GB len %~1 ... (nhap mat khau root neu duoc hoi)
%SystemRoot%\System32\tar.exe -czf - data_pack demo_samples data/nuScenes-mini | ssh root@%~1 "mkdir -p /opt/boxcoach3d && tar -xzf - -C /opt/boxcoach3d && df -h / | tail -1"
set ERR=%ERRORLEVEL%
rmdir /s /q demo_samples
if not "%ERR%"=="0" (echo LOI khi chep du lieu. & exit /b 1)
echo XONG: du lieu da nam o /opt/boxcoach3d tren VPS.
