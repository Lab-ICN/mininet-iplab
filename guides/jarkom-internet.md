## Jarkom TIF: Internet Guide

Lab ini milik pengajar dan harus menyala selama kelas memakai eBGP atau IXP. Isinya
AS di luar kelompok (Tier1 dan Stub) serta route server semua IXP. Semuanya sudah
terkonfigurasi, dan konfigurasinya dibuat ulang setiap Lab dimulai.

AS kelompok (3, 4, 13, 14) berjalan di Lab masing-masing. Semua sambungan antar-Lab dan
IXP memakai Cross-connect, yang dibuat otomatis saat Lab menyala. Lihat di Class Overview,
tab **Cross-connects**: `as3-as4` berarti link AS 3 ke AS 4, dan `ixp81` berarti IXP 81.

Untuk memperagakan link putus, buka menu sebuah Lab di halaman itu dan pilih **Disable**,
lalu **Enable** untuk memulihkannya. Bila sambungan terlanjur dilepas dengan **Disconnect**,
hentikan dan nyalakan lagi Lab-nya untuk menyambungkannya kembali.

`AS2-host` (`2.101.0.1`) menjalankan server web untuk Modul 11.

Dari `AS1-host`, `curl localhost:8080/matrix` menampilkan keterjangkauan semua AS, termasuk
kelompok. Tabel yang sama dan looking glass dapat dibuka di browser pada port `8051`. `curl localhost:8080/traceroute/[IP]` melacak jalur dari AS 1.

Terminal router di sini dapat dipakai sebagai looking glass, misalnya di `AS1`:

- `vtysh -c 'show bgp summary'`
- `vtysh -c 'show bgp ipv4 unicast'`

Di Lab ini, AS N menandai rute dengan community `N:10` (dari customer), `N:20` (dari
peer atau IXP), dan `N:30` (dari provider).

### Mengganti Guide kelompok

Jalankan di server dengan nomor modul 2 sampai 11, atau `lengkap` untuk Guide lengkap. Lab tidak perlu dihentikan,
dan mahasiswa cukup memuat ulang halaman:

- `python3 ~/mininet-iplab/jarkom/guide.py 3`

### Mengembalikan pekerjaan kelompok

Bila jadwal cadangan sudah dipasang di server, pekerjaan semua kelompok disalin setiap malam dan
disimpan 14 hari. Untuk mengembalikannya, jalankan di server:

- `bash ~/mininet-iplab/jarkom/cadangan.sh daftar kelompok3`
- `bash ~/mininet-iplab/jarkom/cadangan.sh pulihkan kelompok3 [NAMA DARI DAFTAR]`

Lab kelompok itu dihentikan, keadaan terakhirnya dicadangkan, lalu dinyalakan lagi secara otomatis. Terminal dan
Packet Capture kelompok itu tertutup, jadi minta mereka mengunduh PCAP lebih dulu dan memuat ulang halaman sesudahnya.
