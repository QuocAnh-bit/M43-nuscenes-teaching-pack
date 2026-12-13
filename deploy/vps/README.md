# Deploy BoxCoach3D lên VPS

Cần: VPS Ubuntu 22.04/24.04, **2 vCPU · 4 GB RAM · 40 GB ổ**, có IP công khai.

1. **Máy Windows**, đóng gói dữ liệu (data_pack, bài mẫu, nuScenes-mini; khoảng 6 GB):
   `powershell -ExecutionPolicy Bypass -File deploy\vps\pack_data.ps1`
2. **Chép code và dữ liệu lên VPS:**
   `ssh root@IP "git clone -b feat/studio-3d-drive https://github.com/QuocAnh-bit/M43-nuscenes-teaching-pack.git /opt/boxcoach3d"`
   `scp ..\boxcoach3d_data.tar.gz root@IP:/opt/boxcoach3d/`
3. **Trên VPS:**
   ```bash
   cd /opt/boxcoach3d && tar -xzf boxcoach3d_data.tar.gz
   cp deploy/vps/.env.example deploy/vps/.env && nano deploy/vps/.env   # DOMAIN=<ip-gạch-ngang>.sslip.io, M43_ACCESS_KEY=...
   bash deploy/vps/setup_vps.sh
   ```
4. Mở `https://DOMAIN` và nhập mã truy cập. Caddy tự xin chứng chỉ HTTPS (Let's Encrypt).

Đáp án giảng viên nằm trong `data_pack/`, chỉ lộ ra sau khi nhập mã truy cập. Không đưa dữ liệu này lên dịch vụ host công khai.
