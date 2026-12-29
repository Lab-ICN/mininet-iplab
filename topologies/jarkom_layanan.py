"""Layanan Matrix, Measurement, DNS, dan pencatatan Cross-connect untuk satu Lab. Dijalankan oleh LabNet, bukan manual.

Satu proses melayani semua node: socket dibuka di dalam network namespace tiap node,
sehingga RAM yang dipakai jauh lebih kecil daripada satu server per node.
"""

import base64
import ctypes
import ipaddress
import json
import os
import subprocess
import sys
import tempfile
import threading
import time
import urllib.error
import urllib.request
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


def catat_sambungan(sambungan):
    """Daftarkan sambungan Lab ini ke web, supaya tampil dan bisa diatur di halaman Cross-connects.

    Link-nya sudah tersambung tanpa ini. Bila pencatatan gagal, hanya tampilan web yang kurang.
    """
    pengajar = [a.split(':') for a in os.environ.get('MNIPLAB_USERS', '').split(',') if a.endswith(':instructor')]
    if not pengajar or not sambungan:
        return
    api = f"http://127.0.0.1:{os.environ.get('MNIPLAB_PORT', 8050)}/api"
    kepala = {'Content-Type': 'application/json'}

    def kirim(jalur, isi=None, **tambahan):
        q = urllib.request.Request(api + jalur, method='POST', headers=kepala | tambahan,
                                   data=json.dumps(isi).encode() if isi else None)
        return urllib.request.urlopen(q, timeout=300)

    # Satu permintaan per Cross-connect, karena web membaca konfigurasi semua router pada tiap permintaan.
    anggota = {}
    for kunci, node, intf, nama in sambungan:
        anggota.setdefault(nama, []).append({'key': kunci, 'node': node, 'interface': intf})
    sisa, batas = list(anggota.items()), time.time() + 900
    while sisa and time.time() < batas:
        try:
            if 'Cookie' not in kepala:
                akun = base64.b64encode(':'.join(pengajar[0][:2]).encode()).decode()
                with kirim('/login', Authorization=f'Basic {akun}') as jawab:
                    kepala['Cookie'] = jawab.headers['Set-Cookie'].split(';')[0]
            nama, daftar = sisa[0]
            isi = {'members': daftar}
            for jalur, badan in ((f'/admin/cross-connects/{nama}/members', isi),
                                 ('/admin/cross-connects', {'name': nama, **isi})):
                try:
                    try:
                        kirim(jalur, badan).close()
                    except urllib.error.HTTPError as e:
                        jawaban = json.loads(e.read() or '{}')
                        if f'already connected to {nama}' in str(jawaban.get('detail')):
                            sisa.pop(0)  # permintaan sebelumnya selesai setelah batas waktu
                            break
                        ganda = jawaban.get('duplicates') if e.code == 409 else None
                        if not ganda:
                            raise
                        # Alamat atau AS yang salah isi oleh kelompok tetap disambungkan; web memberi tanda DUPLICATE.
                        kirim(jalur, badan | {'confirm': True, 'seen_duplicates': ganda}).close()
                    sisa.pop(0)
                    break
                except urllib.error.HTTPError as e:
                    if e.code == 401:
                        return  # password pengajar sudah diganti lewat web
                    if e.code != 404:
                        raise
            else:
                time.sleep(2)  # Lab ini belum terdaftar menyala
        except (OSError, ValueError):
            # Lab lain bisa membuat Cross-connect yang sama pada saat bersamaan.
            sisa.append(sisa.pop(0))
            time.sleep(1)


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
    # Sebelum setns: thread baru mewarisi jaringan pembuatnya, dan web ada di jaringan server.
    threading.Thread(target=catat_sambungan, args=(atur['sambungan'],), daemon=True).start()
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
