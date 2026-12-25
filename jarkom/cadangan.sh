#!/usr/bin/env bash
# Cadangan pekerjaan kelompok (config router, host, VLAN, tunnel). Dijalankan di VM oleh asisten.
#
#   bash cadangan.sh simpan                     simpan semua kelompok sekarang
#   bash cadangan.sh daftar kelompok3           cadangan yang tersedia untuk satu akun
#   bash cadangan.sh pulihkan kelompok3 NAMA    kembalikan satu akun; NAMA dari daftar
#
# Cadangan disimpan di ~/cadangan-lab selama 14 hari.
#
# Jadwal tiap malam, lewat crontab -e (19.00 UTC = 02.00 WIB):
#   0 19 * * * bash $HOME/mininet-iplab/jarkom/cadangan.sh simpan >> $HOME/cadangan-lab/catatan.log 2>&1
set -euo pipefail
umask 077

TEMPAT=${CADANGAN_DIR:-$HOME/cadangan-lab}
WADAH=mininet-iplab

gagal() { echo "$*" >&2; exit 1; }

simpan() {
  local nama
  nama=$(TZ=WIB-7 date +%Y-%m-%d_%H%M%S)
  tmp=$TEMPAT/.$nama.tmp
  mkdir -p "$TEMPAT"
  trap 'rm -f "$tmp"' EXIT
  # Dibaca sebagai root di kontainer, karena berkas FRR bisa tertutup untuk user biasa.
  docker exec "$WADAH" tar -C /mininet-iplab -czf - group-config > "$tmp"
  tar -tzf "$tmp" > /dev/null
  mv "$tmp" "$TEMPAT/$nama.tar.gz"
  # Yang lama hanya dihapus setelah cadangan baru terbukti utuh.
  find "$TEMPAT" -maxdepth 1 -name '*.tar.gz' -mtime +14 -delete
  echo "Tersimpan: $nama"
}

daftar() {
  local arsip baris ada=
  for arsip in "$TEMPAT"/*.tar.gz; do
    [ -e "$arsip" ] || break
    tar -tzf "$arsip" "group-config/$1" > /dev/null 2>&1 || continue
    baris=$(tar -xzOf "$arsip" --wildcards "group-config/$1/*/frr.conf" 2> /dev/null | wc -l) || true
    echo "$(basename "$arsip" .tar.gz)   $baris baris config router"
    ada=1
  done
  [ "$ada" ] || gagal "Belum ada cadangan untuk $1."
}

pulihkan() {
  local arsip=$TEMPAT/$2.tar.gz menyala
  [ -f "$arsip" ] || gagal "Cadangan $2 tidak ada. Lihat: bash $0 daftar $1"
  tar -tzf "$arsip" "group-config/$1" > /dev/null 2>&1 || gagal "Cadangan $2 tidak memuat $1."
  # Lab yang menyala akan menimpa hasil pemulihan dengan keadaannya sendiri.
  # Yang dilihat isinya, bukan exit code: grep melapor galat bila ada proses yang selesai saat dibaca.
  menyala=$(docker exec "$WADAH" sh -c 'grep -lsz "^MNIPLAB_CONFIG_COPY=.*/group-config/$1/" /proc/[0-9]*/environ; true' _ "$1")
  if [ "$menyala" ]; then
    gagal "Lab $1 masih menyala. Tekan Stop Lab dulu, lalu ulangi."
  fi
  echo "Keadaan sekarang disimpan dulu, supaya pemulihan ini bisa dibatalkan."
  simpan
  docker exec -i "$WADAH" sh -euc '
    cd /mininet-iplab/group-config
    baru=.pulih-$1; lama=.lama-$1
    rm -rf "$baru" "$lama"; mkdir "$baru"
    tar -C "$baru" -xzf - "group-config/$1"
    [ ! -e "$1" ] || mv "$1" "$lama"
    mv "$baru/group-config/$1" "$1"
    rm -rf "$baru" "$lama"
  ' _ "$1" < "$arsip"
  echo "$1 dikembalikan ke $2. Nyalakan Lab dengan Start biasa, bukan Start clean."
}

perintah=${1:-}
if [ "$perintah" != simpan ] && ! [[ ${2:-} =~ ^[A-Za-z0-9_-]+$ ]]; then perintah=; fi
if [ "$perintah" = pulihkan ] && ! [[ ${3:-} =~ ^[0-9_-]+$ ]]; then perintah=; fi
case $perintah in
  simpan) simpan ;;
  daftar) daftar "$2" ;;
  pulihkan) pulihkan "$2" "$3" ;;
  *) sed -n '2,11s/^# \{0,1\}//p' "$0" >&2; exit 2 ;;
esac
