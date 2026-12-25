## Jarkom TIF: Internet Guide

Lab ini milik pengajar dan harus menyala selama kelas memakai eBGP atau IXP. Isinya
AS di luar kelompok (Tier1 dan Stub) serta route server semua IXP. Semuanya sudah
terkonfigurasi, dan konfigurasinya dibuat ulang setiap Lab dimulai.

Switch `AS3`, `AS4`, `AS13`, `AS14` mewakili AS milik kelompok, yang berjalan di Lab masing-masing. Link
langsung antar-kelompok tidak tampil di sini. Jangan ubah VLAN pada switch itu.

`AS2-host` (`2.101.0.1`) menjalankan server web untuk Modul 11.

Dari `AS1-host`, `curl localhost:8080/matrix` menampilkan keterjangkauan semua AS, termasuk
kelompok. Tabel yang sama dan looking glass dapat dibuka di browser pada port `8051`. `curl localhost:8080/traceroute/[IP]` melacak jalur dari AS 1.

Terminal router di sini dapat dipakai sebagai looking glass, misalnya di `AS1`:

- `vtysh -c 'show bgp summary'`
- `vtysh -c 'show bgp ipv4 unicast'`

Di Lab ini, AS N menandai rute dengan community `N:10` (dari customer), `N:20` (dari
peer atau IXP), dan `N:30` (dari provider).

### Mengembalikan pekerjaan kelompok

Bila jadwal cadangan sudah dipasang di server, pekerjaan semua kelompok disalin setiap malam dan
disimpan 14 hari. Untuk mengembalikannya, hentikan Lab kelompok itu, lalu jalankan di server:

- `bash ~/mininet-iplab/jarkom/cadangan.sh daftar kelompok3`
- `bash ~/mininet-iplab/jarkom/cadangan.sh pulihkan kelompok3 [NAMA DARI DAFTAR]`

Setelah itu, nyalakan Lab dengan Start biasa, bukan Start clean.
