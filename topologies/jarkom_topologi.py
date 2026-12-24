"""Topologi Jarkom TIF: satu Lab per Transit AS, ditambah Lab pengajar untuk AS lainnya.

Tiap Lab tetap proses terpisah. Sambungannya adalah patch port Open vSwitch ke
bridge bersama, jadi semua Lab harus berjalan di kontainer yang sama.
"""

import fcntl
import subprocess
import tempfile
from pathlib import Path

from jarkom_kelas import IXP, KELAS, KELOMPOK, SIMULASI, WEB_AS, antar_as, hubungan, tujuan_ixp
from mininet.log import info
from mniplab import mnIPLab
from mniplab.errors import ConfigurationError

# Nama router -> Y
ROUTERS = {
    'OLTE': 1, 'LUZE': 2, 'ZURI': 3, 'BASE': 4,
    'BERN': 5, 'BELL': 6, 'CHUR': 7, 'LAUS': 8,
}

# Urutan baris = K (mulai 1). Ujung pertama memakai X.0.K.1, ujung kedua X.0.K.2.
LINKS = [
    ('OLTE', 'ZURI'), ('OLTE', 'LUZE'), ('OLTE', 'BERN'), ('OLTE', 'BASE'),
    ('LUZE', 'ZURI'), ('LUZE', 'BELL'), ('ZURI', 'CHUR'), ('ZURI', 'BELL'),
    ('ZURI', 'BASE'), ('BASE', 'LAUS'), ('BERN', 'LAUS'),
]

VLANS = (10, 20)
L2_UPLINKS = [('LAUS', 'S1'), ('BELL', 'S2')]  # TCW, TCS
L2_LINKS = [('S2', 'S3')]
SWITCHES = ('S1', 'S2', 'S3')

# Usulan, mengikuti contoh wiki mini-Internet ETH.
L3_LINK = {'bw': 1, 'delay': '5ms'}
L2_LINK = {'bw': 10, 'delay': '1ms'}


# Dipasang di kedua ujung, jadi totalnya sama dengan L3_LINK.
EXT_LINK = {'bw': 1, 'delay': '2.5ms'}


def layanan(x):
    """Node layanan: (nama, router, interface di router, subnet). Router .1, layanan .2."""
    return [
        ('MATRIX', 'LUZE', 'matrix', f'{x}.0.198'),
        ('MEASUREMENT', 'LAUS', 'measurement', f'{x}.0.199'),
        ('DNS', 'BELL', 'dns', f'198.{x}.0'),
    ]


def _ovs(*args):
    return subprocess.run(['ovs-vsctl', '--timeout=5', *args], capture_output=True, text=True)


class LabNet(mnIPLab):
    """mnIPLab yang menyambungkan sebagian switch-nya ke bridge bersama antar-Lab."""

    def __init__(self, pemilik, **kwargs):
        # Interface dibuat di namespace bersama sebelum dipindah ke node, jadi dua Lab
        # yang dibangun bersamaan akan bentrok nama. Kunci lepas sendiri bila proses mati.
        self._antrean = open(Path(tempfile.gettempdir(), 'jarkom-lab.lock'), 'w')
        fcntl.flock(self._antrean, fcntl.LOCK_EX)
        super().__init__(topo=None, controller=None, **kwargs)
        self.pemilik = pemilik  # misalnya as10; unik di antara Lab yang menyala
        self.bersama = []  # (nama switch, bridge bersama, VLAN pemisah atau None)
        self.akses = []  # (interface switch, VLAN)
        self.konfigurasi_awal = {}  # router -> isi frr.conf yang selalu dimuat ulang
        self.perintah_awal = []  # (node, perintah shell)

    def start(self):
        try:
            self._mulai()
        finally:
            self._antrean.close()

    def _mulai(self):
        for bridge in {b for _, b, _ in self.bersama}:
            if _ovs('port-to-br', f'{self.pemilik}-{bridge}').returncode == 0:
                raise ConfigurationError(
                    f'Lab {self.pemilik} sudah menyala di akun lain. Hentikan Lab itu lebih dahulu.')
        super().start()
        for router, isi in self.konfigurasi_awal.items():
            with tempfile.NamedTemporaryFile('w', suffix='.conf') as berkas:
                berkas.write(isi)
                berkas.flush()
                self[router].cmd(f'vtysh -f {berkas.name}')
        for node, perintah in self.perintah_awal:
            self[node].cmd(perintah)
        for intf, vlan in self.akses:
            intf.node.set_access(intf, vlan)
        for switch, bridge, vlan in self.bersama:
            sini, sana = f'{self.pemilik}-{bridge}', f'{bridge}-{self.pemilik}'
            hasil = _ovs(
                '--may-exist', 'add-br', bridge,
                '--', '--may-exist', 'add-port', bridge, sana,
                '--', 'set', 'interface', sana, 'type=patch', f'options:peer={sini}',
                '--', 'add-port', self.bridge_name(switch), sini,
                '--', 'set', 'interface', sini, 'type=patch', f'options:peer={sana}',
                *(('--', 'set', 'port', sini, f'tag={vlan}') if vlan else ()))
            if hasil.returncode:
                raise ConfigurationError(f'Gagal menyambungkan {switch}: {hasil.stderr.strip()}')


def build_as(x, frr_dir='./frr-config/jarkom-as/%(name)s'):
    """Bangun AS X. Router, host, dan VLAN sengaja kosong untuk praktikan.

    Args:
        x: Nomor AS, yaitu nomor kelompok dan oktet pertama alamatnya.
        frr_dir: Pola direktori konfigurasi FRR awal tiap router.
    """
    net = LabNet(f'as{x}', autoSetMacs=True)

    info('*** Router dan host langsung\n')
    routers = {}
    for name in ROUTERS:
        routers[name] = net.addRouter(name, proto='OSPF,BGP', frr_dir=frr_dir)
    for name, router in routers.items():
        host = net.addHost(f'{name}-host')
        net.addLink(router, host, intfName1='host', intfName2=f'{name}router')

    info('*** Link internal\n')
    for a, b in LINKS:
        net.addLink(routers[a], routers[b],
                    intfName1=f'port_{b}', intfName2=f'port_{a}', **L3_LINK)

    info('*** Node layanan\n')
    for name, router, intf, subnet in layanan(x):
        node = net.addHost(name, defaultRoute=f'via {subnet}.1')
        # MEASUREMENT-eth0 melewati batas 15 karakter nama interface Linux.
        net.addLink(routers[router], node, intfName1=intf, intfName2=f'{router}router',
                    params2={'ip': f'{subnet}.2/24'})

    info('*** TCW dan TCS\n')
    # Port switch tidak diberi intfName: nama bawaannya memuat Lab key agar
    # tidak bentrok antar-Group.
    switches = {name: net.addSwitch(name) for name in SWITCHES}
    for router, switch in L2_UPLINKS:
        trunk = f'{router}-L2'
        net.addLink(routers[router], switches[switch], intfName1=trunk, **L2_LINK)
        for vlan in VLANS:
            routers[router].add_subinterface(trunk, vlan)
    for a, b in L2_LINKS:
        net.addLink(switches[a], switches[b], **L2_LINK)
    for switch in SWITCHES:
        for vlan in VLANS:
            host = net.addHost(f'H{vlan}-{switch}')
            net.addLink(host, switches[switch], intfName1=f'port_{switch}', **L2_LINK)

    info('*** Sambungan antar-AS\n')
    for router, peran, intf, _, _, lawan in antar_as(x):
        nama = f'IXP{lawan}' if peran == 'ixp' else f'AS{lawan}'
        # dpid bawaan AS1 sama dengan S1, jadi diberi nomor sendiri.
        net.addLink(routers[router], net.addSwitch(nama, dpid=f'{0x1000 + lawan:016x}'), intfName1=intf,
                    **(L2_LINK if peran == 'ixp' else EXT_LINK))
        net.bersama.append((nama, bridge_bersama(x, peran, lawan), None))

    return net


def bridge_bersama(n, peran, lawan):
    return f'ixp{lawan}' if peran == 'ixp' else f'as{min(n, lawan)}as{max(n, lawan)}'


def build_internet():
    """Bangun AS di luar kelompok beserta semua IXP, sudah terkonfigurasi.

    AS kelompok tampil sebagai switch AS[X]; tiap link di sana dipisah VLAN dan
    diteruskan ke Lab kelompok itu. Konfigurasi selalu dibuat ulang saat Lab mulai.
    """
    net = LabNet('sim')
    router, switch = {}, {}
    for n in SIMULASI:
        router[n] = net.addRouter(f'AS{n}', proto='BGP')
        host = net.addHost(f'AS{n}-host', defaultRoute=f'via {n}.101.0.2')
        net.addLink(router[n], host, intfName1='host', intfName2=f'AS{n}router',
                    params2={'ip': f'{n}.101.0.1/24'})
        net.konfigurasi_awal[f'AS{n}'] = simulasi_conf(n)
    skrip = Path(__file__).resolve().parents[1] / 'jarkom/praktikum/web-server.py'
    net.perintah_awal = [
        # Tanpa ini, capture menampilkan segmen TCP gabungan yang melebihi MTU.
        (f'AS{WEB_AS}-host', f'ethtool -K AS{WEB_AS}router tso off gso off'),
        (f'AS{WEB_AS}-host', f'python3 {skrip} {WEB_AS}.101.0.1 >/dev/null 2>&1 &'),
    ]
    for i in IXP:
        switch[i] = net.addSwitch(f'IXP{i}')
        net.addLink(net.addRouter(f'RS{i}', proto='BGP'), switch[i], intfName1=f'ixp_{i}', **L2_LINK)
        net.konfigurasi_awal[f'RS{i}'] = route_server_conf(i)
        net.bersama.append((f'IXP{i}', f'ixp{i}', None))
    for x in KELOMPOK:
        switch[x] = net.addSwitch(f'AS{x}')

    for n in SIMULASI:
        for peran, intf, _, _, lawan in hubungan(n):
            if peran == 'ixp':
                net.addLink(router[n], switch[lawan], intfName1=intf, **L2_LINK)
            elif lawan in KELOMPOK:
                link = net.addLink(router[n], switch[lawan], intfName1=intf, **EXT_LINK)
                net.akses.append((link.intf2, n))
                net.bersama.append((f'AS{lawan}', bridge_bersama(n, peran, lawan), n))
            elif n < lawan:
                net.addLink(router[n], router[lawan], intfName1=intf, intfName2=f'ext_{n}', **L3_LINK)
    return net


def build_modul1():
    """Bangun Lab Modul 1: dua subnet dan satu router. Hanya gateway PC1 dan PC2 yang belum diisi."""
    net = LabNet('modul1')
    router = net.addRouter('ZURI')
    sw = net.addSwitch('SW1')
    net.addLink(router, sw, intfName1='lan_103')
    for nama, ip in (('PC1', '10.103.0.1/24'), ('PC2', '10.103.0.3/24')):
        net.addLink(net.addHost(nama), sw, intfName1='eth0', params1={'ip': ip})
    pc3 = net.addHost('PC3', defaultRoute='via 10.104.0.2')
    net.addLink(router, pc3, intfName1='lan_104', intfName2='eth0', params2={'ip': '10.104.0.1/24'})
    net.konfigurasi_awal['ZURI'] = '\n'.join([
        'interface lan_103', ' ip address 10.103.0.2/24', 'exit',
        'interface lan_104', ' ip address 10.104.0.2/24', 'exit', ''])
    return net


def kebijakan(n):
    """Route-map provider/customer/peer AS n, dengan community n:10, n:20, dan n:30."""
    baris = [f'ip prefix-list OWN seq 5 permit {n}.0.0.0/8',
             f'bgp community-list standard CUSTOMER seq 5 permit {n}:10']
    for peran, pref, tanda in (('CUSTOMER', 200, 10), ('PEER', 150, 20), ('PROVIDER', 100, 30)):
        baris += [f'route-map FROM_{peran} permit 10', f' set local-preference {pref}',
                  f' set community {n}:{tanda}', 'exit']
    baris += ['route-map TO_CUSTOMER permit 10', 'exit']
    ekspor = {'TO_PEER': [], 'TO_PROVIDER': []}
    for peran, _, _, _, ixp in hubungan(n):
        if peran == 'ixp':
            ekspor[f'TO_IXP_{ixp}'] = [
                ' set community ' + ' '.join(f'{ixp}:{m}' for m in tujuan_ixp(n, ixp))]
    for nama, aksi in ekspor.items():
        baris += [f'route-map {nama} permit 10', ' match ip address prefix-list OWN', *aksi, 'exit',
                  f'route-map {nama} permit 20', ' match community CUSTOMER', *aksi, 'exit']
    return baris


def ebgp(peran, lawan, asn):
    """Baris neighbor eBGP: (bagian umum, bagian address-family)."""
    umum = [f' neighbor {lawan} remote-as {asn}', f' neighbor {lawan} timers 5 15',
            f' neighbor {lawan} timers connect 5']
    if peran == 'ixp':
        # Route server tidak menaruh AS-nya di AS path.
        umum.append(f' no neighbor {lawan} enforce-first-as')
    masuk = 'FROM_PEER' if peran == 'ixp' else f'FROM_{peran.upper()}'
    keluar = f'TO_IXP_{asn}' if peran == 'ixp' else f'TO_{peran.upper()}'
    return umum, [f'  neighbor {lawan} route-map {masuk} in', f'  neighbor {lawan} route-map {keluar} out']


def simulasi_conf(n):
    """Konfigurasi AS simulasi: satu router dengan kebijakan ekspor lengkap."""
    baris = ['interface lo', f' ip address {n}.151.0.1/24', 'exit',
             'interface host', f' ip address {n}.101.0.2/24', 'exit', f'ip route {n}.0.0.0/8 Null0']
    bgp, af = [], [f'  network {n}.0.0.0/8']
    for peran, intf, alamat, lawan, asn in hubungan(n):
        baris += [f'interface {intf}', f' ip address {alamat}/24', 'exit']
        umum, keluarga = ebgp(peran, lawan, asn)
        bgp += umum
        af += keluarga
    return '\n'.join([*baris, *kebijakan(n), f'router bgp {n}', f' bgp router-id {n}.151.0.1', *bgp,
                      ' address-family ipv4 unicast', *af, ' exit-address-family', 'exit', ''])


def route_server_conf(ixp):
    """Rute diteruskan ke AS N hanya bila membawa community IXP:N."""
    alamat = f'180.{ixp}.0.{ixp}'
    bgp, af, akhir = [], [], []
    for n in IXP[ixp]:
        lawan = f'180.{ixp}.0.{n}'
        bgp += [f' neighbor {lawan} remote-as {n}', f' neighbor {lawan} timers connect 10']
        af += [f'  neighbor {lawan} route-server-client',
               f'  neighbor {lawan} route-map ACCEPT_ALL in',
               f'  neighbor {lawan} route-map TO_{n} out']
        akhir += [f'bgp community-list standard TO_{n} seq 5 permit {ixp}:{n}',
                  f'route-map TO_{n} permit 10', f' match community TO_{n}', 'exit']
    return '\n'.join([
        f'interface ixp_{ixp}', f' ip address {alamat}/24', 'exit',
        'route-map ACCEPT_ALL permit 10', 'exit', *akhir,
        f'router bgp {ixp}', f' bgp router-id {alamat}', ' timers bgp 5 15', *bgp,
        ' address-family ipv4 unicast', *af, ' exit-address-family', 'exit', ''])
