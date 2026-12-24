"""Server web Modul 11. Pakai: python3 web-server.py [IP host ini]

/private/protected.html meminta akun latihan student:root; /bigfile.html berukuran sekitar 100 KB.
"""

import base64
import sys
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from socketserver import TCPServer

# Akun dummy dari modul, sengaja lemah agar terbaca di Wireshark.
AKUN = 'Basic ' + base64.b64encode(b'student:root').decode()


def halaman(judul, isi):
    return f'<html><head><title>{judul}</title></head><body>\n{isi}\n</body></html>\n'.encode()


HALAMAN = {
    '/': halaman('Jarkom TIF', '<h1>Server web praktikum Jarkom TIF</h1>'),
    '/private/protected.html': halaman('Protected', '<h1>Anda berhasil membuka halaman terlindungi</h1>'),
    '/bigfile.html': halaman('Big file', '\n'.join(
        f'<p>Baris {i:04d}: {"praktikum jaringan komputer " * 3}</p>' for i in range(1, 1001))),
}


class Web(BaseHTTPRequestHandler):
    protocol_version = 'HTTP/1.1'
    timeout = 30

    def do_GET(self):
        kode, isi = 200, HALAMAN.get(self.path)
        if isi is None:
            kode, isi = 404, halaman('404', '<h1>404 Not Found</h1>')
        elif self.path.startswith('/private/') and self.headers.get('Authorization') != AKUN:
            kode, isi = 401, halaman('401', '<h1>401 Unauthorized</h1>')
        self.send_response(kode)
        if kode == 401:
            self.send_header('WWW-Authenticate', 'Basic realm="Praktikum Jarkom"')
        self.send_header('Content-Type', 'text/html; charset=utf-8')
        self.send_header('Content-Length', str(len(isi)))
        self.end_headers()
        self.wfile.write(isi)


class Server(ThreadingHTTPServer):
    def server_bind(self):
        # HTTPServer mencari nama DNS host di sini, dan itu lama sekali tanpa server DNS.
        TCPServer.server_bind(self)


if __name__ == '__main__':
    if len(sys.argv) != 2:
        sys.exit(__doc__)
    server = Server((sys.argv[1], 80), Web)
    print('Server web siap di port 80. CTRL+C untuk berhenti.', flush=True)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print()
