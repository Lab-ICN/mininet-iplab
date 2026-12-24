"""Peta hubungan dan alamat antar-AS, dibaca dari classes/jarkom-kelas.json.

Tidak memakai Mininet, sehingga pasang.py dapat memakainya juga.
"""

import json
from pathlib import Path

KELAS = json.loads((Path(__file__).resolve().parents[1] / 'classes/jarkom-kelas.json').read_text(encoding='utf-8'))
IXP = {int(i): peserta for i, peserta in KELAS['ixp'].items()}
KELOMPOK = KELAS['kelompok']
SEMUA_AS = [n for region in KELAS['region'] for n in region]
SIMULASI = [n for n in SEMUA_AS if n not in KELOMPOK]

# AS simulasi yang host-nya menjalankan server web Modul 11.
WEB_AS = 2

# Router border tiap kelompok. Nomor AS lebih kecil menempati router pertama.
BORDER = {'provider': ('BASE', 'ZURI'), 'peer': ('BERN',), 'customer': ('BELL', 'LAUS'), 'ixp': ('CHUR',)}


def hubungan(n):
    """Semua sesi eBGP AS n: [(peran lawan, interface, alamat sendiri, alamat lawan, AS lawan)]."""
    lawan = [('provider', p) for p, c in KELAS['provider_customer'] if c == n]
    lawan += [('peer', b if a == n else a) for a, b in KELAS['peer'] if n in (a, b)]
    lawan += [('customer', c) for p, c in KELAS['provider_customer'] if p == n]
    hasil = []
    for peran, m in sorted(lawan, key=lambda p: (list(BORDER).index(p[0]), p[1])):
        subnet = f'179.{min(n, m)}.{max(n, m)}'
        hasil.append((peran, f'ext_{m}', f'{subnet}.{n}', f'{subnet}.{m}', m))
    return hasil + [('ixp', f'ixp_{i}', f'180.{i}.0.{n}', f'180.{i}.0.{i}', i)
                    for i, peserta in IXP.items() if n in peserta]


def antar_as(x):
    """Hubungan kelompok x beserta routernya: [(router, *hubungan)]."""
    nomor = dict.fromkeys(BORDER, 0)
    hasil = []
    for baris in hubungan(x):
        peran = baris[0]
        hasil.append((BORDER[peran][nomor[peran]], *baris))
        nomor[peran] += 1
    return hasil


def tujuan_ixp(n, ixp):
    """Peserta IXP yang diberi rute AS n: hanya AS dari region lain."""
    return [m for region in KELAS['region'] if n not in region for m in region if m in IXP[ixp]]


def periksa():
    """Tolak peta yang menghasilkan alamat bentrok atau kelompok tanpa router border."""
    assert len(set(SEMUA_AS)) == len(SEMUA_AS), 'nomor AS ganda di region'
    for n in SEMUA_AS:
        # 127 loopback, 179 eBGP, 180 IXP, 198 DNS.
        assert 1 <= n <= 223 and n not in (127, 179, 180, 198) and n not in IXP, f'AS {n} tidak dapat dipakai'
    assert WEB_AS in SIMULASI, f'AS {WEB_AS} (server web) harus AS simulasi'
    pasangan = [frozenset(p) for p in KELAS['provider_customer'] + KELAS['peer']]
    assert len(set(pasangan)) == len(pasangan), 'hubungan ganda'
    dipakai = {n for p in pasangan for n in p}.union(KELOMPOK, *IXP.values())
    assert dipakai <= set(SEMUA_AS), f'AS tanpa region: {dipakai - set(SEMUA_AS)}'
    for x in KELOMPOK:
        for peran, router in BORDER.items():
            jumlah = sum(h[0] == peran for h in hubungan(x))
            assert jumlah <= len(router), f'AS {x}: {jumlah} {peran}, router border hanya {len(router)}'
