#!/usr/bin/env python3
"""Hentikan atau nyalakan Lab satu kelompok lewat akunnya sendiri, sama seperti tombol di web.

    docker exec mininet-iplab python3 /mininet-iplab/jarkom/kendali_lab.py henti kelompok3
    docker exec mininet-iplab python3 /mininet-iplab/jarkom/kendali_lab.py nyala kelompok3

Dijalankan di kontainer oleh cadangan.sh. Config router yang belum write memory disimpan sebelum berhenti.
"""

import base64
import json
import subprocess
import sys
import time
import urllib.error
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

DASAR = Path('/mininet-iplab')
API = 'http://127.0.0.1:8050/api'


def masuk(akun):
    env = dict(b.strip().split('=', 1) for b in (DASAR / '.env').read_text().splitlines() if '=' in b and b[0] != '#')
    sandi = {nama: s for nama, s, *_ in (a.split(':') for a in env['MNIPLAB_USERS'].split(','))}
    if akun not in sandi:
        sys.exit(f'Akun {akun} tidak ada di .env.')
    kunci = base64.b64encode(f'{akun}:{sandi[akun]}'.encode()).decode()
    jawab = urllib.request.urlopen(urllib.request.Request(
        f'{API}/login', method='POST', headers={'Authorization': f'Basic {kunci}'}), timeout=30)
    kepala = {'Cookie': jawab.headers['Set-Cookie'].split(';')[0], 'Content-Type': 'application/json'}

    def api(jalur, data=None):
        isi = None if data is None else json.dumps(data).encode()
        return json.load(urllib.request.urlopen(urllib.request.Request(API + jalur, data=isi, headers=kepala), timeout=200))
    return api


def henti(akun, api):
    status = api('/status')
    if not status.get('running'):
        return
    routers = sorted(p.parent.name for p in (DASAR / 'frr-config/jarkom-as').glob('*/frr.conf'))

    def tulis(r):
        return subprocess.run(['./util/connect_node.sh', '--lab', status['key'], r, 'vtysh', '-c', 'write memory'],
                              cwd=DASAR, stdin=subprocess.DEVNULL, capture_output=True, timeout=60).returncode
    with ThreadPoolExecutor(4) as p:
        gagal = [r for r, kode in zip(routers, p.map(tulis, routers)) if kode]
    if gagal:
        sys.exit(f"Config {', '.join(gagal)} gagal disimpan, jadi Lab {akun} tidak dihentikan.")
    api(f"/labs/{status['key']}/stop", {})
    for _ in range(60):
        if not api('/status').get('running'):
            print(f'Lab {akun} dihentikan.')
            return
        time.sleep(1)
    sys.exit(f'Lab {akun} belum berhenti setelah satu menit. Periksa di web.')


def nyala(akun, api):
    if not api('/status').get('running'):
        api('/labs', {'example_id': akun.replace('kelompok', 'jarkom-as')})
    if not api('/status').get('running'):
        sys.exit(f'Lab {akun} gagal menyala. Nyalakan dari web dengan Start biasa, bukan Start clean.')
    print(f'Lab {akun} menyala lagi. Minta kelompok memuat ulang halaman web (F5).')


if __name__ == '__main__':
    kelompok = [f'kelompok{x}' for x in json.loads((DASAR / 'classes/jarkom-kelas.json').read_text())['kelompok']]
    if len(sys.argv) != 3 or sys.argv[1] not in ('henti', 'nyala'):
        sys.exit(__doc__)
    if sys.argv[2] not in kelompok:
        sys.exit(f"{sys.argv[2]} bukan akun kelompok. Pilihan: {', '.join(kelompok)}")
    try:
        {'henti': henti, 'nyala': nyala}[sys.argv[1]](sys.argv[2], masuk(sys.argv[2]))
    except urllib.error.HTTPError as e:
        sys.exit(f'Web lab menolak: HTTP {e.code} {e.read().decode(errors="replace")[:200]}')
    except OSError as e:
        sys.exit(f'Web lab tidak bisa dihubungi: {e}')
