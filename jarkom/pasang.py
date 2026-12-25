#!/usr/bin/env python3
"""Pasang lab Jarkom ke checkout Mininet-IPLab: Lab tiap kelompok dan Lab pengajar.

Di dalam repo Mininet-IPLab: python3 jarkom/pasang.py
Dari folder lain:            python3 pasang.py /path/ke/mininet-iplab
Peta AS diatur di classes/jarkom-kelas.json; jalankan lagi setelah mengubahnya.
"""

import json
import shutil
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
# Di dalam repo, sumbernya adalah repo itu sendiri.
SUMBER = HERE / 'iplab' if (HERE / 'iplab').is_dir() else HERE.parent
sys.path.insert(0, str(SUMBER / 'topologies'))
sys.dont_write_bytecode = True

from jarkom_kelas import IXP, KELOMPOK, SEMUA_AS, SIMULASI, WEB_AS, antar_as, periksa  # noqa: E402

# Posisi node lawan di dekat router border, dalam gambar Lab kelompok.
TEPI = {'BASE': (295, 95), 'ZURI': (731, 255), 'BERN': (385, 600),
        'BELL': (930, 690), 'LAUS': (40, 730), 'CHUR': (960, 610)}
# Gambar Lab pengajar mengikuti topologi tingkat AS (Gambar 1.1 modul).
PETA = {5: (190, 400), 3: (350, 400), 1: (510, 400), 6: (190, 560), 4: (350, 560), 2: (510, 560),
        12: (990, 400), 14: (1150, 400), 16: (1310, 400), 11: (990, 560), 13: (1150, 560), 15: (1310, 560),
        81: (750, 180), 80: (750, 480), 82: (750, 780)}

BERKAS_AS = '''#!/usr/bin/env python3
"""Lab kelompok Jarkom TIF: AS @X@. Dibuat oleh pasang.py."""

import functools
import sys
from pathlib import Path

AKAR = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(AKAR / 'topologies'), str(AKAR)]

from jarkom_topologi import build_as
from mniplab import parse_lab_args, run_lab

build_network = functools.partial(build_as, @X@)

if __name__ == '__main__':
    args = parse_lab_args('Jarkom TIF: AS @X@')
    run_lab(build_network(), enable_web=args.enable_web, web_host=args.web_host,
            web_port=args.web_port, log_level=args.log_level)
'''

PANDUAN_INTERNET = '''## Jarkom TIF: Internet Guide

Lab ini milik pengajar dan harus menyala selama kelas memakai eBGP atau IXP. Isinya
AS di luar kelompok (Tier1 dan Stub) serta route server semua IXP. Semuanya sudah
terkonfigurasi, dan konfigurasinya dibuat ulang setiap Lab dimulai.

Switch @SWITCH@ mewakili AS milik kelompok, yang berjalan di Lab masing-masing. Link
langsung antar-kelompok tidak tampil di sini. Jangan ubah VLAN pada switch itu.

`AS@WEB_AS@-host` (`@WEB_AS@.101.0.1`) menjalankan server web untuk Modul 11.

Dari `AS1-host`, `curl localhost:8080/matrix` menampilkan keterjangkauan semua AS, termasuk
kelompok. Tabel yang sama dan looking glass dapat dibuka di browser pada port `8051`. `curl localhost:8080/traceroute/[IP]` melacak jalur dari AS 1.

Terminal router di sini dapat dipakai sebagai looking glass, misalnya di `AS1`:

- `vtysh -c 'show bgp summary'`
- `vtysh -c 'show bgp ipv4 unicast'`

Di Lab ini, AS N menandai rute dengan community `N:10` (dari customer), `N:20` (dari
peer atau IXP), dan `N:30` (dari provider).

### Mengembalikan pekerjaan kelompok

Bila jadwal cadangan sudah dipasang di server, pekerjaan semua kelompok disalin setiap malam dan
disimpan 14 hari. Untuk mengembalikannya, hentikan Lab kelompok itu, lalu jalankan di server:

- `bash ~/mininet-iplab/jarkom/cadangan.sh daftar kelompok3`
- `bash ~/mininet-iplab/jarkom/cadangan.sh pulihkan kelompok3 [NAMA DARI DAFTAR]`

Setelah itu, nyalakan Lab dengan Start biasa, bukan Start clean.
'''


def tulis(path, isi):
    path.write_text(isi, encoding='utf-8', newline='\n')


def main(target):
    katalog = target / 'examples' / 'labs.json'
    if not katalog.is_file():
        sys.exit(f'{target} bukan checkout Mininet-IPLab (examples/labs.json tidak ada)')
    periksa()
    if target.resolve() != SUMBER:
        shutil.copytree(SUMBER, target, dirs_exist_ok=True,
                        ignore=shutil.ignore_patterns('__pycache__'))

    examples = target / 'examples'
    salinan = target / 'guides'  # untuk dibaca di GitHub; web membaca examples/guides
    salinan.mkdir(exist_ok=True)
    panduan = (HERE / 'templat/panduan-as.md').read_text(encoding='utf-8')
    layout = json.loads((HERE / 'templat/layout-as.json').read_text(encoding='utf-8'))
    seed = sorted(p.relative_to(SUMBER).as_posix()
                  for p in (SUMBER / 'frr-config/jarkom-as').glob('*/frr.conf'))
    panduan = panduan.replace('@WEB@', f'{WEB_AS}.101.0.1')
    entries = []

    def daftarkan(id_, nama, deskripsi, posisi, isi_panduan, **lain):
        tulis(examples / 'guides' / f'{id_}.md', isi_panduan)
        tulis(salinan / f'{id_}.md', isi_panduan)
        tulis(examples / 'layouts' / f'{id_}.json', json.dumps(
            {'version': 1, 'nodes': {n: {'x': x, 'y': y} for n, (x, y) in posisi.items()}}, indent=2) + '\n')
        entries.append({'id': id_, 'area': 'Inter-domain', 'name': nama, 'description': deskripsi,
                        'file': f'{id_}.py', 'node_count': len(posisi), **lain,
                        'guide': f'examples/guides/{id_}.md', 'layout': f'examples/layouts/{id_}.json'})

    daftarkan('jarkom-modul1', 'Jarkom TIF: Modul 1',
              'Dua subnet dan satu router siap pakai untuk latihan subnet dan default gateway.',
              {'PC1': (300, 250), 'PC2': (300, 550), 'SW1': (550, 400), 'ZURI': (800, 400), 'PC3': (1050, 400)},
              (HERE / 'templat/panduan-modul1.md').read_text(encoding='utf-8'),
              protocols=[], persistent_config=False)

    for x in KELOMPOK:
        luar = antar_as(x)
        posisi = {n: (p['x'], p['y']) for n, p in layout.items()}
        posisi |= {f"{'IXP' if peran == 'ixp' else 'AS'}{n}": TEPI[r] for r, peran, _, _, _, n in luar}
        isi = panduan.replace('@X@', str(x))
        isi = isi.replace('@INTERFACE_LUAR@', ''.join(
            f"| {r} | `{i}` | {'IXP' if peran == 'ixp' else 'AS'} {n} |\n" for r, peran, i, _, _, n in luar))
        isi = isi.replace('@ALAMAT_LUAR@', ''.join(
            f"| {r} | {'IXP' if peran == 'ixp' else peran.capitalize()} | `{i}` | `{a}/24` | `{l}` | {n} |\n"
            for r, peran, i, a, l, n in luar))
        tulis(examples / f'jarkom-as{x}.py', BERKAS_AS.replace('@X@', str(x)))
        daftarkan(f'jarkom-as{x}', f'Jarkom TIF: AS {x}',
                  f'Transit AS {x}: 8 router, TCW, dan TCS tanpa konfigurasi awal, terhubung ke Tier1, Stub, peer, dan IXP.',
                  posisi, isi, protocols=['BGP', 'OSPF'], persistent_config=True, assets=seed)

    # AS baru tanpa posisi ditaruh berjajar di bawah.
    peta = {n: PETA.get(n, (190 + 90 * i, 900)) for i, n in enumerate([*SEMUA_AS, *IXP])}
    posisi = {f'AS{n}': peta[n] for n in SEMUA_AS}
    posisi |= {f'AS{n}-host': (peta[n][0], peta[n][1] + (-90 if peta[n][1] < 480 else 90)) for n in SIMULASI}
    for i in IXP:
        posisi |= {f'IXP{i}': peta[i], f'RS{i}': (peta[i][0], peta[i][1] + (-90 if peta[i][1] < 480 else 90))}
    daftarkan('jarkom-internet', 'Jarkom TIF: Internet',
              'Tier1, Stub, dan semua IXP yang terhubung ke Lab kelompok. Dijalankan oleh pengajar.', posisi,
              PANDUAN_INTERNET.replace('@SWITCH@', ', '.join(f'`AS{x}`' for x in KELOMPOK)).replace('@WEB_AS@', str(WEB_AS)),
              protocols=['BGP'], persistent_config=False)

    lama = json.loads(katalog.read_text(encoding='utf-8'))
    tulis(katalog, json.dumps([e for e in lama if not e['id'].startswith('jarkom-')] + entries,
                              indent=2, ensure_ascii=False) + '\n')
    print(', '.join(e['id'] for e in entries), f'terpasang di {target}')


if __name__ == '__main__':
    if len(sys.argv) == 1 and SUMBER == HERE.parent:
        main(SUMBER)
    elif len(sys.argv) == 2 and SUMBER != HERE.parent:
        main(Path(sys.argv[1]))
    else:
        sys.exit(__doc__)
