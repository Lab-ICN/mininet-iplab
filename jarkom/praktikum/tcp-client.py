"""Klien TCP Modul 10. Pakai: python3 tcp-client.py [IP server]"""

import sys
from socket import AF_INET, SOCK_STREAM, socket

if len(sys.argv) != 2:
    sys.exit(__doc__)
with socket(AF_INET, SOCK_STREAM) as klien:
    klien.connect((sys.argv[1], 15151))
    klien.sendall(input('Ketik kalimat huruf kecil: ').encode())
    print('Dari server:', klien.recv(1024).decode())
