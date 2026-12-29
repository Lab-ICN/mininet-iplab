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
menyalakan web, serta menjadwalkan cadangan malam dan penyalaan lab setelah reboot. Skrip aman dijalankan ulang.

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

Lab pengajar dan semua Lab kelompok menyala sendiri setelah VM reboot. Hasilnya tercatat di `~/nyalakan-lab.log`.
Setelah pemasangan pertama, atau bila hanya kontainernya yang dinyalakan ulang, jalankan sendiri:

```bash
bash ~/mininet-iplab/jarkom/nyalakan-lab.sh
```

Lab yang sudah menyala dilewati. Mengembalikan pekerjaan kelompok dari cadangan: lihat `cadangan.sh`.
Lab kelompok itu dihentikan dan dinyalakan lagi secara otomatis.

## Mengganti Guide tiap modul

Panel Guide di web bisa diganti sesuai modul yang sedang dikerjakan, dari 2 sampai 11:

```bash
python3 ~/mininet-iplab/jarkom/guide.py 3
```

Perintah itu berlaku untuk semua kelompok di VM tersebut dan tidak mengganggu Lab yang menyala. Mahasiswa memuat
ulang halamannya (F5). Tanpa angka, skrip menampilkan Guide yang sedang aktif. `guide.py lengkap` mengembalikan
Guide lengkap.

Isi tiap modul ada di `jarkom/templat/modul/`. Baris `@BAGIAN ...@` mengambil bagian berjudul sama dari
`jarkom/templat/panduan-as.md`. Menjalankan `pasang.py` mengembalikan Guide lengkap, jadi pilih modulnya lagi sesudahnya.
Di VM yang memakai `git pull`, jalankan `guide.py lengkap` sebelum mengambil kode baru.

## Sambungan antar-Lab

Link antar-AS dan IXP memakai Cross-connect bawaan Mininet-IPLab, yang disambungkan otomatis saat Lab
menyala dan tampil di tab **Cross-connects** akun `admin`. Image harus dibangun dari kode yang sama.

## Memperbarui VM yang sudah berjalan

Setelah mengambil kode baru, hentikan Lab, lalu bangun ulang image dan nyalakan lagi:

```bash
bash jarkom/cadangan.sh simpan
rsync -a --exclude=group-config ./ ~/mininet-iplab-sebelumnya/   # sebelum mengambil kode baru
docker tag mininet-iplab:latest mininet-iplab:sebelumnya
docker compose build mniplab && docker compose up -d
bash jarkom/nyalakan-lab.sh
```

Untuk kembali, salin lagi folder `~/mininet-iplab-sebelumnya` dan beri tag `latest` pada image `sebelumnya`.
Folder itu di-mount ke kontainer, jadi mengembalikan image saja tidak cukup.

## Mengganti AS kelompok

Ubah `classes/jarkom-kelas.json`, lalu jalankan `python3 jarkom/pasang.py`.
