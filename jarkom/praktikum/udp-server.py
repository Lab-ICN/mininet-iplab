"""Server UDP Modul 10. Pakai: python3 udp-server.py [IP host ini]"""

import sys
from socket import AF_INET, SOCK_DGRAM, socket

if len(sys.argv) != 2:
    sys.exit(__doc__)
server = socket(AF_INET, SOCK_DGRAM)
server.bind((sys.argv[1], 16161))
print('Server UDP siap di port 16161. CTRL+C untuk berhenti.', flush=True)
try:
    while True:
        pesan, pengirim = server.recvfrom(2048)
        print(f'Dari {pengirim[0]}:{pengirim[1]}: {pesan.decode(errors="replace")}', flush=True)
        server.sendto(pesan.upper(), pengirim)
except KeyboardInterrupt:
    print()
