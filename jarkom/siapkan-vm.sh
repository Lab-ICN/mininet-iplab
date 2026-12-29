#!/usr/bin/env bash
# Siapkan satu VM Ubuntu untuk satu topologi Jarkom TIF. Jalankan sebagai user biasa yang punya sudo:
#
#   git clone -b jarkom-tif https://github.com/Lab-ICN/mininet-iplab.git ~/mininet-iplab
#   bash ~/mininet-iplab/jarkom/siapkan-vm.sh
#
# Aman dijalankan ulang: akun, penugasan, dan pekerjaan kelompok yang sudah ada tidak diubah.
set -euo pipefail

MODUL=(openvswitch sit 8021q sch_netem sch_htb sch_hfsc sch_ingress cls_flower act_gact)

langkah() { echo; echo "== $*"; }
gagal() { echo "GAGAL: $*" >&2; exit 1; }

[ "$(id -u)" -ne 0 ] || gagal "jalankan sebagai user biasa, bukan root atau sudo."
cd "$(dirname "$(readlink -f "$0")")/.."
[ -f docker-compose.override.yml ] || gagal "$PWD bukan checkout branch jarkom-tif."
if systemd-detect-virt -cq 2> /dev/null; then gagal "ini kontainer (LXC). Lab butuh VM penuh."; fi

langkah "Memeriksa ukuran VM"
ram=$(awk '/^MemTotal/ {print int($2 / 1024)}' /proc/meminfo)
disk=$(df -Pm . | awk 'NR == 2 {print $4}')
swap=$(awk '/^SwapTotal/ {print int($2 / 1024)}' /proc/meminfo)
echo "RAM $ram MB, swap $swap MB, disk kosong $disk MB"
[ "$ram" -ge 3200 ] || echo "PERINGATAN: RAM di bawah 4 GB belum pernah diuji untuk satu topologi."
[ "$swap" -ge 1500 ] || echo "PERINGATAN: swap di bawah 1,5 GB. Uji beban dengan Packet Capture memakai swap sampai 0,8 GB."
[ "$disk" -ge 8000 ] || echo "PERINGATAN: disk kosong di bawah 8 GB bisa habis saat membangun image."

langkah "Paket dasar dan Docker"
kurang=()
for pasangan in curl:curl python3:python3 crontab:cron; do
  command -v "${pasangan%%:*}" > /dev/null || kurang+=("${pasangan##*:}")
done
if [ ${#kurang[@]} -gt 0 ]; then
  sudo apt-get update -q
  sudo apt-get install -y -q "${kurang[@]}"
fi
if ! command -v docker > /dev/null; then
  if [ ! -e /etc/docker/daemon.json ]; then
    # Sama dengan VM pertama. Jaringan bawaan Docker (172.17-31.x) bisa bentrok dengan jaringan kampus.
    sudo mkdir -p /etc/docker
    echo '{"default-address-pools": [{"base": "10.10.0.0/16", "size": 24}]}' | sudo tee /etc/docker/daemon.json > /dev/null
  fi
  skrip=$(mktemp)
  curl -fsSL https://get.docker.com -o "$skrip"
  sudo sh "$skrip"
  rm -f "$skrip"
fi
sudo docker info > /dev/null || gagal "Docker belum menyala. Cek: sudo systemctl status docker"
sudo docker compose version > /dev/null || gagal "plugin Docker Compose belum terpasang."
# Cadangan malam memanggil docker tanpa sudo.
id -nG "$USER" | grep -qw docker || sudo usermod -aG docker "$USER"

langkah "Modul kernel"
if ! sudo modprobe -a "${MODUL[@]}"; then
  sudo apt-get update -q
  sudo apt-get install -y -q "linux-modules-extra-$(uname -r)" || true
  sudo modprobe -a "${MODUL[@]}" || gagal "modul kernel tidak lengkap. Pakai kernel linux-generic, lalu ulangi."
fi
printf '%s\n' "${MODUL[@]}" | sudo tee /etc/modules-load.d/mininet-iplab.conf > /dev/null
echo "Dimuat sekarang dan setiap boot: ${MODUL[*]}"

langkah "Akun dan penugasan lab"
python3 - <<'PY'
import json, os, secrets
from pathlib import Path

kelompok = json.loads(Path('classes/jarkom-kelas.json').read_text(encoding='utf-8'))['kelompok']


def buat(nama, isi, mode):
    try:
        berkas = os.open(nama, os.O_WRONLY | os.O_CREAT | os.O_EXCL, mode)
    except FileExistsError:
        print(f'{nama} sudah ada, tidak diubah')
        return
    with os.fdopen(berkas, 'w', encoding='utf-8') as f:
        f.write(isi)
    print(f'{nama} dibuat')


akun = [('admin', 'instructor'), *((f'kelompok{x}', 'learner') for x in kelompok)]
buat('.env', 'MNIPLAB_LAB_MODE=multi\n'
     'MNIPLAB_USERS=' + ','.join(f'{nama}:Jk7{secrets.token_hex(6)}:{peran}' for nama, peran in akun) + '\n'
     f'MNIPLAB_LAB_CAP={len(akun)}\n'
     'MNIPLAB_LAB_BUILDER_TIMEOUT=180\n', 0o600)
buat('assignments.json', json.dumps(
    {'version': 1, 'assignments': {f'kelompok{x}': [f'jarkom-as{x}'] for x in kelompok}}, indent=2) + '\n', 0o644)
PY

mkdir -p group-config  # supaya cadangan berjalan walau belum ada Lab yang pernah menyala

langkah "Image dan web"
asal=$(sudo docker inspect -f '{{index .Config.Labels "com.docker.compose.project.working_dir"}}' mininet-iplab 2> /dev/null || true)
[ -z "$asal" ] || [ "$asal" = "$PWD" ] || gagal "web lab sudah berjalan dari $asal, bukan dari $PWD."
if sudo docker image inspect mininet-iplab:latest > /dev/null 2>&1; then
  echo "Memakai image mininet-iplab:latest yang sudah ada"
  sudo docker compose up -d
else
  # Satu kali sudo: build bisa melewati masa ingat password sudo (15 menit).
  sudo sh -c 'docker compose build mniplab && docker compose up -d'
fi
for port in 8050 8051; do
  for _ in $(seq 90); do
    if curl -fs -o /dev/null -m 5 "http://127.0.0.1:$port/"; then continue 2; fi
    sleep 1
  done
  gagal "web di port $port tidak menjawab. Cek: sudo docker compose ps"
done

langkah "Cadangan malam"
if crontab -l 2> /dev/null | grep -q 'jarkom/cadangan.sh'; then
  echo "Jadwal sudah ada, tidak diubah"
else
  mkdir -p -m 700 "$HOME/cadangan-lab"
  jam=$(date -d 'TZ="WIB-7" 02:00' +'%-M %-H')  # ke zona waktu VM
  { crontab -l 2> /dev/null || true
    echo "# Cadangan pekerjaan kelompok, 02.00 WIB"
    echo "$jam * * * bash \"$PWD/jarkom/cadangan.sh\" simpan >> \"\$HOME/cadangan-lab/catatan.log\" 2>&1"
  } | crontab -
  echo "Terpasang, tiap 02.00 WIB"
fi

langkah "Lab menyala sendiri setelah reboot"
if crontab -l 2> /dev/null | grep -q 'jarkom/nyalakan-lab.sh'; then
  echo "Jadwal sudah ada, tidak diubah"
else
  { crontab -l 2> /dev/null || true
    echo "# Nyalakan Lab pengajar dan semua Lab kelompok setelah VM menyala"
    echo "@reboot bash \"$PWD/jarkom/nyalakan-lab.sh\" >> \"\$HOME/nyalakan-lab.log\" 2>&1"
  } | crontab -
  echo "Terpasang"
fi

alamat=$(ip -4 route get 192.0.2.1 2> /dev/null | sed -n 's/.* src \([0-9.]*\).*/\1/p' || true)
langkah "Selesai"
echo "Web lab : http://${alamat:-ALAMAT-VM}:8050"
echo "Matrix  : http://${alamat:-ALAMAT-VM}:8051"
echo "Password: grep USERS $PWD/.env"
id -nG | grep -qw docker || echo "Keluar lalu masuk lagi sebelum menjalankan cadangan.sh dan nyalakan-lab.sh, supaya grup docker aktif."
echo "Berikutnya, nyalakan semua Lab: bash $PWD/jarkom/nyalakan-lab.sh"
