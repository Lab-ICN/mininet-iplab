"""Klien UDP Modul 10. Pakai: python3 udp-client.py [IP server]"""

import sys
from socket import AF_INET, SOCK_DGRAM, socket

if len(sys.argv) != 2:
    sys.exit(__doc__)
with socket(AF_INET, SOCK_DGRAM) as klien:
    klien.settimeout(5)
    klien.sendto(input('Ketik kalimat huruf kecil: ').encode(), (sys.argv[1], 16161))
    try:
        print('Dari server:', klien.recvfrom(2048)[0].decode())
    except TimeoutError:
        print('Tidak ada balasan dalam 5 detik. UDP tidak memberi tahu apakah pesan sampai.')
