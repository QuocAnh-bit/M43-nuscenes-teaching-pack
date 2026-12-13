#!/usr/bin/env bash
# Chay tren VPS Ubuntu 22.04/24.04 (quyen root), tu thu muc goc repo da giai nen du lieu.
set -euo pipefail
cd "$(dirname "$0")/../.."
if ! command -v docker >/dev/null; then
  curl -fsSL https://get.docker.com | sh
fi
[ -f deploy/vps/.env ] || { cp deploy/vps/.env.example deploy/vps/.env; echo "Sua deploy/vps/.env (DOMAIN, M43_ACCESS_KEY) roi chay lai."; exit 1; }
grep -q 'Doi_Ma_Nay_Truoc_Khi_Chay' deploy/vps/.env && { echo "Hay doi M43_ACCESS_KEY trong deploy/vps/.env"; exit 1; }
[ -d data_pack/teacher ] || { echo "Thieu data_pack/ (giai nen boxcoach3d_data.tar.gz vao thu muc goc repo)"; exit 1; }
mkdir -p data demo_samples
command -v ufw >/dev/null && { ufw allow OpenSSH; ufw allow 80/tcp; ufw allow 443/tcp; ufw --force enable; } || true
docker compose -f deploy/vps/docker-compose.vps.yml --env-file deploy/vps/.env up -d --build
. deploy/vps/.env
echo "Xong. Mo https://$DOMAIN va nhap ma truy cap."
