# Lab Jarkom TIF

Satu VM menjalankan satu topologi: empat AS kelompok (3, 4, 13, 14) dan satu lab pengajar.
Kelas dengan delapan kelompok memakai dua VM yang sama persis. Kedua VM tidak saling tersambung.

## Memasang VM baru

Kebutuhan: VM Ubuntu Server (bukan LXC), RAM 4 GB, swap 2 GB, 2 CPU, disk 20 GB, internet, dan user dengan `sudo`.

```bash
git clone -b jarkom-tif https://github.com/Lab-ICN/mininet-iplab.git ~/mininet-iplab
bash ~/mininet-iplab/jarkom/siapkan-vm.sh
```

Skrip memasang Docker bila belum ada, membangun image, membuat akun dengan password acak,
menyalakan web, dan menjadwalkan cadangan malam. Skrip aman dijalankan ulang.

Image yang dibangun hari ini bisa memuat versi FRR yang lebih baru daripada VM lama. Supaya semua VM
memakai versi yang sama, salin image dari VM lama lebih dulu. Skrip akan memakainya:

```bash
ssh VM-LAMA 'docker save mininet-iplab:latest | gzip -1' | gunzip | sudo docker load
```

Perintah itu butuh Docker di VM baru. Bila belum ada, atur dulu jaringannya supaya tidak bentrok dengan
jaringan kampus, lalu pasang Docker dari <https://docs.docker.com/engine/install/ubuntu/>:

```bash
sudo mkdir -p /etc/docker
echo '{"default-address-pools": [{"base": "10.10.0.0/16", "size": 24}]}' | sudo tee /etc/docker/daemon.json
```

## Setelah VM menyala

1. Akun `admin` menyalakan Lab `Jarkom TIF: Internet`.
2. Tiap kelompok menyalakan Lab AS-nya.

Ulangi keduanya setiap VM selesai reboot. Mengembalikan pekerjaan kelompok dari cadangan: lihat `cadangan.sh`.

## Mengganti AS kelompok

Ubah `classes/jarkom-kelas.json`, lalu jalankan `python3 jarkom/pasang.py`.
