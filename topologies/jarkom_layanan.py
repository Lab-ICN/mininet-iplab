"""Layanan Matrix, Measurement, dan DNS untuk satu Lab. Dijalankan oleh LabNet, bukan manual.

Satu proses melayani semua node: socket dibuka di dalam network namespace tiap node,
sehingga RAM yang dipakai jauh lebih kecil daripada satu server per node.
"""

import ctypes
import ipaddress
import json
import os
import subprocess
import sys
import tempfile
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from socketserver import TCPServer

from jarkom_kelas import KELOMPOK, SEMUA_AS

PORT = 8080
JEDA = 30  # detik antar-pengukuran matrix
# Dibaca bersama oleh semua Lab di kontainer, jadi matrix tetap tampil saat jaringan putus.
HASIL = Path('/tmp/jarkom-matrix')
PERINTAH_BGP = ('show bgp ipv4 unicast', 'show bgp summary', 'show bgp ipv4 unicast detail')
BANTUAN = f'''Jarkom TIF, layanan pengukuran

/matrix            tabel keterjangkauan antar-AS, diperbarui tiap {JEDA} detik
/traceroute/[IP]   traceroute dari AS ini ke alamat IPv4 tujuan
'''
giliran = threading.Semaphore(4)


def target(n):
    """Alamat yang di-ping untuk menilai AS n. Di AS kelompok: Matrix Target pada CHUR-host."""
    return f'{n}.107.0.1' if n in KELOMPOK else f'{n}.101.0.1'


def di_node(pid, *perintah):
    return ['nsenter', '-t', str(pid), '-n', *perintah]


def simpan(nama, isi):
    sementara = HASIL / f'{nama}.tmp'
    sementara.write_text(json.dumps(isi))
    os.replace(sementara, HASIL / f'{nama}.json')


def rekam_bgp(router):
    """Salin tabel BGP tiap router untuk looking glass, supaya halaman web tidak menjalankan perintah."""
    for nama, pid in router:
        try:
            simpan(f'bgp-{nama}', [subprocess.run(
                ['nsenter', '-t', str(pid), '-n', '-m', 'vtysh', '-c', perintah], stdin=subprocess.DEVNULL,
                capture_output=True, text=True, errors='replace', timeout=10, check=True).stdout for perintah in PERINTAH_BGP])
        except subprocess.SubprocessError:
            pass  # hasil lama menjadi basi, dan halaman menampilkannya sebagai tidak menyala


def ukur(n, pid):
    alamat = ' '.join(target(m) for m in SEMUA_AS)
    hasil = subprocess.run(di_node(pid, 'sh', '-c', f'for t in {alamat}; do '
                                   'ping -c 2 -i 0.3 -W 1 -q $t >/dev/null 2>&1 && echo $t & done; wait'),
                           stdin=subprocess.DEVNULL, capture_output=True, text=True, timeout=20)
    simpan(n, hasil.stdout.split())


def hasil_ukur(nama):
    """Isi terakhir dari simpan(nama), atau None bila Lab-nya tidak lagi melapor."""
    berkas = HASIL / f'{nama}.json'
    try:
        return json.loads(berkas.read_text()) if time.time() - berkas.stat().st_mtime < 3 * JEDA else None
    except (OSError, ValueError):
        return None


def matrix():
    baris = ['Baris = AS asal, kolom = AS tujuan', '+ terjangkau   . tidak terjangkau   ? Lab asal tidak menyala', '',
             '      ' + ''.join(f'{m:>4}' for m in SEMUA_AS)]
    for n in SEMUA_AS:
        bisa = hasil_ukur(n)
        baris.append(f'AS{n:>3} ' + ''.join(
            f"{'?' if bisa is None else '+' if target(m) in bisa else '.':>4}" for m in SEMUA_AS))
    return '\n'.join(baris) + '\n'


class Layanan(BaseHTTPRequestHandler):
    timeout = 30

    def do_GET(self):
        kode, isi = 200, BANTUAN
        if self.path == '/matrix':
            isi = matrix()
        elif self.path.startswith('/traceroute/'):
            kode, isi = self.traceroute(self.path.removeprefix('/traceroute/'))
        elif self.path != '/':
            kode = 404
        self.send_response(kode)
        self.send_header('Content-Type', 'text/plain; charset=utf-8')
        self.end_headers()
        self.wfile.write(isi.encode())

    def traceroute(self, tujuan):
        try:
            tujuan = str(ipaddress.IPv4Address(tujuan))
        except ValueError:
            return 400, 'Tujuan harus berupa alamat IPv4, misalnya /traceroute/3.101.0.1\n'
        if not giliran.acquire(blocking=False):
            return 503, 'Sedang banyak pengukuran. Coba lagi sebentar.\n'
        try:
            hasil = subprocess.run(di_node(self.server.pid, 'traceroute', '-n', '-q', '1', '-w', '1', '-m', '15', tujuan),
                                   stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                                   text=True, timeout=25)
            return 200, f'Dari AS {self.server.asal}:\n{hasil.stdout}'
        except subprocess.TimeoutExpired:
            return 504, 'Traceroute terlalu lama.\n'
        finally:
            giliran.release()

    def log_message(self, *_):
        pass


class Server(ThreadingHTTPServer):
    def server_bind(self):
        # HTTPServer mencari nama DNS host di sini, dan itu lama sekali tanpa server DNS.
        TCPServer.server_bind(self)


def main(atur):
    libc = ctypes.CDLL(None, use_errno=True)
    server = []
    for n, pid in atur['http']:
        with open(f'/proc/{pid}/ns/net') as ns:
            if libc.setns(ns.fileno(), 0x40000000):  # CLONE_NEWNET
                raise OSError(ctypes.get_errno(), 'setns')
        s = Server(('', PORT), Layanan)
        s.asal, s.pid = n, pid
        server.append(s)
    for s in server:
        threading.Thread(target=s.serve_forever, daemon=True).start()
    if atur.get('dns'):
        nama = tempfile.NamedTemporaryFile('w', prefix='jarkom-dns-')
        nama.write(atur['nama'])
        nama.flush()
        os.chmod(nama.name, 0o644)
        # Grup root dipertahankan, karena pergantian grup menghapus pdeathsig.
        subprocess.Popen(['setpriv', '--pdeathsig', 'TERM', *di_node(
            atur['dns'], 'dnsmasq', '--keep-in-foreground', '--conf-file=/dev/null', '--pid-file=', '--user=root', '--group=root',
            '--no-resolv', '--no-hosts', '--local=/#/', f'--addn-hosts={nama.name}', '--log-facility=/dev/null')],
            stdin=subprocess.DEVNULL)
    HASIL.mkdir(exist_ok=True)
    while True:
        for n, pid in atur['ukur']:
            threading.Thread(target=ukur, args=(n, pid), daemon=True).start()
        threading.Thread(target=rekam_bgp, args=(atur['bgp'],), daemon=True).start()
        time.sleep(JEDA)


if __name__ == '__main__':
    main(json.loads(sys.stdin.read()))
