## Jarkom TIF: Modul 1 Guide

Lab ini untuk menguji prediksi Anda tentang subnet dan default gateway. Router ZURI,
alamat semua PC, dan jalur balik dari PC3 sudah disiapkan. PC1 dan PC2 belum memiliki
default gateway.

| Perangkat | Interface | Alamat | Default gateway |
|---|---|---|---|
| PC1 | `eth0` | `10.103.0.1/24` | belum ada |
| PC2 | `eth0` | `10.103.0.3/24` | belum ada |
| PC3 | `eth0` | `10.104.0.1/24` | `10.104.0.2` |
| ZURI | `lan_103` | `10.103.0.2/24` | - |
| ZURI | `lan_104` | `10.104.0.2/24` | - |

### Langkah

Klik PC1 untuk membuka Terminal. Tulis prediksi Anda sebelum menjalankan setiap ping.

1. Lihat alamat dan tabel routing: `ip addr show eth0`, lalu `ip route`.
2. Ping PC2, ZURI, dan PC3 dari PC1:
   - `ping -c 3 10.103.0.3`
   - `ping -c 3 10.103.0.2`
   - `ping -c 3 10.104.0.1`
3. Pasang default gateway di PC1: `ip route add default via [IP gateway]`. Pilih alamat
   ZURI yang berada di subnet PC1.
4. Ulangi langkah 2, lalu bandingkan hasilnya dengan prediksi Anda.
5. Lihat siapa penerima paket berikutnya untuk tiap tujuan:
   - `ip route get 10.103.0.3`
   - `ip route get 10.104.0.1`

Untuk mengulang dari awal, hapus gateway dengan `ip route del default`. Perubahan di PC
juga hilang saat Lab dihentikan.
