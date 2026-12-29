## Jarkom TIF: AS 14 Guide

Kelompok Anda mengelola AS 14 (X = 14), sebuah Transit AS dengan 8 router. Router,
host, dan VLAN belum dikonfigurasi. Ikuti modul praktikum untuk mengisinya.

### Sambungan ke Lab lain

Provider, customer, dan IXP berada di Lab pengajar dan sudah terkonfigurasi. Peer Anda
adalah kelompok lain, jadi sesi di BERN baru terbentuk bila mereka sudah mengonfigurasi
sisinya. Lab yang dituju harus sedang menyala.

Router border punya garis pendek ke luar gambar. Itulah link nyata ke Lab lain, tersambung
otomatis saat Lab menyala. *Far end down* berarti Lab di seberangnya sedang mati.

### Melihat alamat IP di topologi

Untuk melihat alamat IP di link antar-router dan link ke AS lain, buka menu **View** pada topologi dan
aktifkan **Node Interfaces**. Alamat muncul dalam waktu sekitar 10 detik: subnet di tengah link dan angka host
(`.1`, `.2`) di kedua ujungnya. Ujung yang belum diisi menampilkan nama port. Bila alamat lengkap yang muncul,
ujung lawan belum diisi atau salah satu alamat keliru: subnet atau mask berbeda, alamat sama di kedua ujung, atau
alamat broadcast. Hanya IPv4 yang ditampilkan. Nama port di link pendek muncul bila node-nya digeser lebih jauh.

### Membuka perangkat

- Klik router atau host untuk membuka Terminal. Di router, jalankan `vtysh`.
- Klik switch untuk membuka panel VLAN. Switch tidak memiliki Terminal.

### Nama interface

| Perangkat | Interface | Terhubung ke |
|---|---|---|
| Router | `port_[ROUTER]` | Router tetangga |
| Router | `host` | Host milik router itu |
| Router | `lo` | Loopback |
| LAUS, BELL | `[ROUTER]-L2.10`, `[ROUTER]-L2.20` | VLAN 10 dan 20 |
| BASE | `ext_11` | AS 11 |
| ZURI | `ext_12` | AS 12 |
| BERN | `ext_13` | AS 13 |
| BELL | `ext_15` | AS 15 |
| LAUS | `ext_16` | AS 16 |
| CHUR | `ixp_81` | IXP 81 |
| LUZE, LAUS, BELL | `matrix`, `measurement`, `dns` | Node layanan |
| `[ROUTER]-host` | `[ROUTER]router` | Router |
| `H10-S1`, `H20-S1`, dan seterusnya | `port_[SWITCH]` | Switch |

### Alamat antar-AS

| Router | Peran lawan | Interface | Alamat Anda | Alamat lawan | AS lawan |
|---|---|---|---|---|---|
| BASE | Provider | `ext_11` | `179.11.14.14/24` | `179.11.14.11` | 11 |
| ZURI | Provider | `ext_12` | `179.12.14.14/24` | `179.12.14.12` | 12 |
| BERN | Peer | `ext_13` | `179.13.14.14/24` | `179.13.14.13` | 13 |
| BELL | Customer | `ext_15` | `179.14.15.14/24` | `179.14.15.15` | 15 |
| LAUS | Customer | `ext_16` | `179.14.16.14/24` | `179.14.16.16` | 16 |
| CHUR | IXP | `ixp_81` | `180.81.0.14/24` | `180.81.0.81` | 81 |

### Menguji eBGP

AS N mengumumkan `N.0.0.0/8`. Untuk menguji, ping host pertama AS itu, yaitu `N.101.0.1`.

Bila link BERN putus, router lawan baru menyadarinya setelah hold time BGP habis
(bawaan 180 detik). Percepat dengan `neighbor [alamat-lawan] timers 5 15`.

### Route server IXP

Route server IXP M beralamat `180.M.0.M`. Ia hanya meneruskan rute yang diberi
community `M:N`, dengan N nomor AS tujuan. Route server tidak menambahkan AS M ke AS
path, sehingga sesi dari CHUR membutuhkan `no neighbor 180.M.0.M enforce-first-as`.

### Port switch

| Switch | eth1 | eth2 | eth3 | eth4 |
|---|---|---|---|---|
| S1 (TCW) | LAUS | H10-S1 | H20-S1 | - |
| S2 (TCS) | BELL | S3 | H10-S2 | H20-S2 |
| S3 (TCS) | S2 | H10-S3 | H20-S3 | - |

### TCP dan UDP

Skrip ada di `/mininet-iplab/jarkom/praktikum/` dan dijalankan dari Terminal host.
Nyalakan server lebih dahulu. Contoh dengan server di BASE-host dan klien di OLTE-host:

| Protokol | Server (BASE-host) | Klien (OLTE-host) |
|---|---|---|
| TCP, port 15151 | `python3 /mininet-iplab/jarkom/praktikum/tcp-server.py 14.104.0.1` | `python3 /mininet-iplab/jarkom/praktikum/tcp-client.py 14.104.0.1` |
| UDP, port 16161 | `python3 /mininet-iplab/jarkom/praktikum/udp-server.py 14.104.0.1` | `python3 /mininet-iplab/jarkom/praktikum/udp-client.py 14.104.0.1` |

### Server web

Server web berada di `2.101.0.1`, di luar AS Anda, jadi eBGP harus sudah berjalan:

- `curl http://2.101.0.1/private/protected.html`
- `curl -u student:root http://2.101.0.1/private/protected.html`
- `curl -o bigfile.html http://2.101.0.1/bigfile.html`

### Merekam paket

Untuk merekam paket, klik host, pilih **Packet Capture**, lalu pilih interface-nya.
Jalankan percobaan, kemudian tekan **Download pcap** dan buka berkasnya di Wireshark.
Unduh sebelum Lab dihentikan, karena rekamannya ikut terhapus.

### DNS, Matrix, dan Measurement

Ketiganya menyala otomatis, tetapi baru terjangkau setelah interface `dns`, `matrix`, dan
`measurement` diberi alamat dan ikut OSPF area 0. Untuk DNS, `198.14.0.0/24` harus ikut
diiklankan BELL karena berada di luar `14.0.0.0/8`. Jalankan dari host mana pun:

| Layanan | Perintah | Kegunaan |
|---|---|---|
| DNS | `dig +short zuri.group14` | Semua alamat router ZURI. Host-nya `host.zuri.group14` |
| Matrix | `curl matrix.group14:8080/matrix` | Tabel AS mana yang bisa menjangkau AS mana, diperbarui tiap 30 detik |
| Measurement | `curl measurement.group1:8080/traceroute/14.101.0.1` | Traceroute dari AS 1 ke AS Anda. Ganti angka 1 dengan nomor AS lain |

Matrix juga dapat dibuka di browser: pakai alamat web lab ini dengan port `8051`, tanpa login.
Di sana ada juga **looking glass**, yaitu tabel BGP AS di luar kelompok dan route server IXP.
Pakai untuk memeriksa apakah rute AS Anda diterima, dan lewat jalur mana.

Matrix menguji `N.107.0.1` di AS kelompok dan `N.101.0.1` di AS lainnya. Bila DNS belum
terjangkau, pakai alamat langsung: `14.0.198.2` untuk Matrix, `N.0.199.2` untuk Measurement
AS kelompok, dan `N.101.0.1` untuk Measurement AS lainnya. DNS hanya terjangkau dari dalam AS
Anda dan hanya dapat dipakai dari host. Di router, pakai alamat IP.

### Menyimpan pekerjaan

- **Router:** jalankan `write memory` dalam `vtysh`. Tanpa itu, perubahan di `vtysh` hilang
  saat Lab dihentikan.
- **Host, VLAN, dan tunnel 6in4:** tersimpan otomatis setiap menit dan saat Lab
  dihentikan, lalu dipasang lagi saat Lab dinyalakan. Konfigurasi yang keliru ikut
  tersimpan, jadi perbaiki sebelum berhenti.
- **Start clean** menghapus semua simpanan, termasuk konfigurasi router.
