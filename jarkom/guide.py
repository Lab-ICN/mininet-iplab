#!/usr/bin/env python3
"""Ganti Guide di web sesuai modul yang sedang dikerjakan. Dijalankan di VM oleh asisten.

  python3 jarkom/guide.py            Guide yang sedang tampil
  python3 jarkom/guide.py 3          Guide Modul 3 (2 sampai 11) untuk semua kelompok
  python3 jarkom/guide.py lengkap    kembali ke Guide lengkap

Lab yang menyala tidak terganggu. Mahasiswa cukup memuat ulang halaman (F5).
Isi Guide ada di jarkom/templat/modul/. pasang.py mengembalikan Guide lengkap.
"""

import os
import re
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
SUMBER = HERE / 'iplab' if (HERE / 'iplab').is_dir() else HERE.parent
sys.path.insert(0, str(SUMBER / 'topologies'))
sys.dont_write_bytecode = True

from jarkom_kelas import IXP, KELAS, KELOMPOK, WEB_AS, antar_as  # noqa: E402

MODUL = range(2, 12)


def panduan(x, modul=None):
    """Isi Guide AS x: satu modul, atau Guide lengkap bila modul kosong."""
    lengkap = (HERE / 'templat/panduan-as.md').read_text(encoding='utf-8')
    isi = lengkap
    if modul:
        # @BAGIAN judul@ mengambil bagian yang sama dari Guide lengkap.
        bagian = {b.split('\n', 1)[0]: f'### {b.strip()}' for b in re.split(r'^### ', lengkap, flags=re.M)[1:]}
        isi = (HERE / f'templat/modul/{modul}.md').read_text(encoding='utf-8')
        isi = re.sub(r'^@BAGIAN (.+)@$', lambda m: bagian[m[1]], isi, flags=re.M)
    luar = antar_as(x)
    ixp = next(n for _, peran, _, _, _, n in luar if peran == 'ixp')
    ganti = {
        '@INTERFACE_LUAR@': ''.join(
            f"| {r} | `{i}` | {'IXP' if peran == 'ixp' else 'AS'} {n} |\n" for r, peran, i, _, _, n in luar),
        '@ALAMAT_LUAR@': ''.join(
            f"| {r} | {'IXP' if peran == 'ixp' else peran.capitalize()} | `{i}` | `{a}/24` | `{l}` | {n} |\n"
            for r, peran, i, a, l, n in luar),
        '@REGION@': ''.join(f"| {i} | {', '.join(map(str, r))} |\n" for i, r in enumerate(KELAS['region'], 1)),
        '@PESERTA_IXP@': ''.join(f"| {i} | {', '.join(map(str, p))} |\n" for i, p in IXP.items()),
        '@WEB@': f'{WEB_AS}.101.0.1', '@IXP@': str(ixp), '@X@': str(x)}
    for kunci, nilai in ganti.items():
        isi = isi.replace(kunci, nilai)
    return isi


def main(pilihan=None):
    folder = SUMBER / 'examples/guides'
    berkas = {x: folder / f'jarkom-as{x}.md' for x in KELOMPOK}
    hilang = [str(b) for b in berkas.values() if not b.is_file()]
    if hilang:
        sys.exit(f'Guide tidak ditemukan: {", ".join(hilang)}. Jalankan pasang.py lebih dulu.')
    if pilihan is not None:
        if pilihan != 'lengkap' and pilihan not in map(str, MODUL):
            sys.exit(f'"{pilihan}" tidak dikenal. Pilih modul 2 sampai 11, atau "lengkap".')
        # Semua isi disusun dulu, jadi templat yang keliru tidak meninggalkan Guide setengah berganti.
        baru = {x: panduan(x, None if pilihan == 'lengkap' else pilihan) for x in KELOMPOK}
        for x, isi in baru.items():
            sementara = berkas[x].with_suffix('.baru')
            sementara.write_text(isi, encoding='utf-8', newline='\n')
            os.replace(sementara, berkas[x])
    for x in KELOMPOK:
        print(f"AS {x}: {berkas[x].read_text(encoding='utf-8').split(chr(10), 1)[0].lstrip('# ')}")
    if pilihan is not None:
        print('Guide sudah diganti. Halaman yang sedang terbuka perlu dimuat ulang (F5).')


if __name__ == '__main__':
    if len(sys.argv) > 2 or sys.argv[1:] in (['-h'], ['--help']):
        sys.exit(__doc__)
    main(*sys.argv[1:])
