"""Server TCP Modul 10. Pakai: python3 tcp-server.py [IP host ini]"""

import sys
from socket import AF_INET, SO_REUSEADDR, SOCK_STREAM, SOL_SOCKET, socket

if len(sys.argv) != 2:
    sys.exit(__doc__)
server = socket(AF_INET, SOCK_STREAM)
# Tanpa ini, server tidak bisa langsung dijalankan ulang setelah CTRL+C.
server.setsockopt(SOL_SOCKET, SO_REUSEADDR, 1)
server.bind((sys.argv[1], 15151))
server.listen(1)
print('Server TCP siap di port 15151. CTRL+C untuk berhenti.', flush=True)
try:
    while True:
        koneksi, pengirim = server.accept()
        with koneksi:
            pesan = koneksi.recv(1024)
            print(f'Dari {pengirim[0]}:{pengirim[1]}: {pesan.decode(errors="replace")}', flush=True)
            koneksi.sendall(pesan.upper())
except KeyboardInterrupt:
    print()
