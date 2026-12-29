"""Topologi Jarkom TIF: satu Lab per Transit AS, ditambah Lab pengajar untuk AS lainnya.

Tiap Lab tetap proses terpisah. Sambungan antar-Lab memakai External Interface dan
Cross-connect bawaan Mininet-IPLab, jadi semua Lab harus berjalan di server yang sama.
"""

import fcntl
import json
import os
import subprocess
import sys
import tempfile
import threading
import time
from pathlib import Path

from jarkom_kelas import IXP, KELAS, KELOMPOK, SIMULASI, WEB_AS, antar_as, hubungan, tujuan_ixp
from mininet.log import info, warn
from mniplab import mnIPLab
from mniplab.crossconnect import bridge as cross_connect
from mniplab.crossconnect.values import CrossConnectName
from mniplab.errors import ConfigurationError, LinkError, NetworkError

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


# Kondisi sambungan antar-Lab, dipasang dengan tc karena Link Config tidak berlaku untuk External Interface.
EXT_LINK = 'delay 5ms rate 1mbit'
IXP_LINK = 'delay 2ms rate 10mbit'


BERKAS_PERANGKAT = 'perangkat.json'
JEDA_SIMPAN = 60  # detik


def layanan(x):
    """Node layanan: (nama, router, interface di router, subnet). Router .1, layanan .2."""
    return [
        ('MATRIX', 'LUZE', 'matrix', f'{x}.0.198'),
        ('MEASUREMENT', 'LAUS', 'measurement', f'{x}.0.199'),
        ('DNS', 'BELL', 'dns', f'198.{x}.0'),
    ]


def nama_dns():
    """Isi berkas hosts untuk node DNS: router.groupN, host.router.groupN, dan layanan semua AS."""
    baris = []
    for x in KELOMPOK:
        milik = {r: [f'{x}.{150 + y}.0.1', f'{x}.{100 + y}.0.2'] for r, y in ROUTERS.items()}
        for k, (a, b) in enumerate(LINKS, 1):
            milik[a].append(f'{x}.0.{k}.1')
            milik[b].append(f'{x}.0.{k}.2')
        for nama, r, _, subnet in layanan(x):
            milik[r].append(f'{subnet}.1')
            baris.append(f'{subnet}.2 {nama.lower()}.group{x}')
        for r, _, _, alamat, _, _ in antar_as(x):
            milik[r].append(alamat)
        for r, daftar in milik.items():
            baris += [f'{a} {r.lower()}.group{x}' for a in daftar]
            baris.append(f'{x}.{100 + ROUTERS[r]}.0.1 host.{r.lower()}.group{x}')
    for n in SIMULASI:
        baris += [f'{a} as{n}.group{n}' for a in
                  (f'{n}.151.0.1', f'{n}.101.0.2', *(h[2] for h in hubungan(n)))]
        baris.append(f'{n}.101.0.1 host.as{n}.group{n} measurement.group{n}')
    baris += [f'180.{i}.0.{i} rs{i}.ixp{i}' for i in IXP]
    return '\n'.join(baris) + '\n'


def _berkas_kunci(pemilik):
    return Path(tempfile.gettempdir(), f'jarkom-{pemilik}.lock')


def kunci_lab(pemilik):
    """Lab key milik as3, as4, sim, dan seterusnya, atau None bila Lab itu tidak menyala."""
    try:
        with _berkas_kunci(pemilik).open() as berkas:
            try:
                fcntl.flock(berkas, fcntl.LOCK_SH | fcntl.LOCK_NB)
            except BlockingIOError:
                return berkas.read()
    except FileNotFoundError:
        pass
    return None


def _gabung(ujung, nama):
    """Masuk ke Cross-connect. Diulang, karena Lab lain yang berhenti bisa sedang menghapus bridge-nya."""
    for sisa in (2, 1, 0):
        try:
            return cross_connect.join(ujung, nama)
        except (LinkError, NetworkError) as e:
            if not sisa:
                warn(f'*** {ujung} belum tersambung ke {nama}: {e}\n')
            time.sleep(1)


def _ovs(*args):
    return subprocess.run(['ovs-vsctl', '--timeout=5', *args], capture_output=True, text=True)


def _ip(node, masukan=None):
    """Baca keadaan jaringan satu node, atau jalankan baris perintah ip di sana.

    Dijalankan di luar shell node, supaya tidak bertabrakan dengan perintah lain di Lab.
    """
    masuk = ['nsenter', '-t', str(node.pid), '-n']
    if masukan is not None:
        return subprocess.run([*masuk, 'ip', '-force', '-batch', '-'], input='\n'.join(masukan) + '\n',
                              capture_output=True, text=True, timeout=20).stderr.strip()
    hasil = subprocess.run(
        [*masuk, 'sh', '-ec', 'ip -j addr; echo @@; ip -j -4 route; echo @@; ip -j -6 route; echo @@; ip -j tunnel'],
        capture_output=True, text=True, timeout=20, check=True)
    return [json.loads(bagian.strip() or '[]') for bagian in hasil.stdout.split('@@')]


def perintah_node(node, router):
    """Baris perintah ip yang memulihkan node. Di router hanya tunnel 6in4 dan rutenya."""
    intfs, rute4, rute6, tunnel = _ip(node)
    baris = []
    if router:
        tunnel = {t['ifname']: t for t in tunnel if t['mode'] == 'ipv6/ip' and t['ifname'] != 'sit0'}
        intfs = [i for i in intfs if i['ifname'] in tunnel]
        baris += [f"tunnel add {t['ifname']} mode sit local {t['local']} remote {t['remote']} "
                  f"ttl {t.get('ttl', 'inherit')}" for t in tunnel.values()]
    else:
        intfs = [i for i in intfs if i['ifname'] != 'lo' and i.get('link_type') == 'ether']
        baris += [f"addr flush dev {i['ifname']} scope global" for i in intfs]
    nama = {i['ifname'] for i in intfs}
    for i in intfs:
        if 'UP' in i['flags']:
            baris.append(f"link set {i['ifname']} up")
        baris += [f"addr replace {a['local']}/{a['prefixlen']} dev {i['ifname']}"
                  + (' nodad' if a['family'] == 'inet6' else '')
                  for a in i['addr_info'] if a['scope'] == 'global']
    # Rute buatan FRR memiliki protocol; rute dari perintah ip tidak.
    # shortcut: rute multipath (nexthops) di host dilewati, tambahkan bila modul memakainya.
    rute = [(r, asal) for daftar, asal in ((rute4, '0.0.0.0/0'), (rute6, '::/0')) for r in daftar
            if 'protocol' not in r and r.get('dev') in nama]
    for r, asal in sorted(rute, key=lambda pasangan: 'gateway' in pasangan[0]):
        baris.append(' '.join(['route replace', asal if r['dst'] == 'default' else r['dst'],
                               *(f'{kata} {r[kunci]}' for kata, kunci in
                                 (('via', 'gateway'), ('dev', 'dev'), ('src', 'prefsrc'), ('metric', 'metric'))
                                 if kunci in r),
                               *(['onlink'] if 'onlink' in r['flags'] else [])]))
    return baris


class LabNet(mnIPLab):
    """mnIPLab yang menyambungkan External Interface-nya sendiri ke Cross-connect saat menyala."""

    def __init__(self, pemilik, **kwargs):
        # Interface dibuat di namespace bersama sebelum dipindah ke node, jadi dua Lab
        # yang dibangun bersamaan akan bentrok nama. Kunci lepas sendiri bila proses mati.
        self._antrean = open(Path(tempfile.gettempdir(), 'jarkom-lab.lock'), 'w')
        fcntl.flock(self._antrean, fcntl.LOCK_EX)
        super().__init__(topo=None, controller=None, **kwargs)
        self.pemilik = pemilik  # misalnya as10; unik di antara Lab yang menyala
        self.sambungan = []  # (node, interface, nama Cross-connect, kondisi tc)
        self._kunci = None
        self.konfigurasi_awal = {}  # router -> isi frr.conf yang selalu dimuat ulang
        self.perintah_awal = []  # (node, perintah shell)
        self.layanan = {}  # http dan ukur: {node: AS}, dns: node, bgp: [router]
        self._pelayan = None
        self.simpan_perangkat = False  # simpan host, VLAN, dan tunnel bersama Config Copy
        self._berhenti = threading.Event()
        self._penyimpan = None

    def start(self):
        try:
            self._mulai()
        finally:
            self._antrean.close()

    def _mulai(self):
        if self.sambungan:
            self._klaim()
        super().start()
        for router, isi in self.konfigurasi_awal.items():
            with tempfile.NamedTemporaryFile('w', suffix='.conf') as berkas:
                berkas.write(isi)
                berkas.flush()
                self[router].cmd(f'vtysh -f {berkas.name}')
        for node, perintah in self.perintah_awal:
            self[node].cmd(perintah)
        # Disambungkan langsung, supaya link antar-Lab tidak bergantung pada pengajar atau web.
        for (node, intf, nama, kondisi), luar in zip(self.sambungan, self.external_interfaces):
            self[node].cmd(f'tc qdisc replace dev {intf} root netem {kondisi}')
            _gabung(luar.host_end, CrossConnectName(nama))
        # Di CLI Mode tidak ada Config Copy, jadi tidak ada yang disimpan.
        if self.simpan_perangkat and self.config_copy_dir:
            self._pulihkan()
            # Baru dibuat setelah pemulihan, supaya keadaan kosong tidak menimpa simpanan.
            self._penyimpan = threading.Thread(target=self._simpan_berkala, daemon=True)
            self._penyimpan.start()
        if self.layanan:
            self._layani()

    def _klaim(self):
        """Tolak Lab kedua untuk AS yang sama. Kunci lepas sendiri bila proses mati."""
        berkas = _berkas_kunci(self.pemilik).open('a+')
        try:
            fcntl.flock(berkas, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            berkas.close()
            raise ConfigurationError(
                f'Lab {self.pemilik} sudah menyala di akun lain. Hentikan Lab itu lebih dahulu.') from None
        berkas.truncate(0)
        berkas.write(self.lab_key)
        berkas.flush()
        self._kunci = berkas

    def sambungkan(self, node, intf, nama, kondisi):
        """Tambah External Interface bernama intf yang masuk ke Cross-connect nama."""
        self.addExternalInterface(node).rename(intf)
        self.sambungan.append((node.name, intf, nama, kondisi))

    def _layani(self):
        atur = {kunci: [(n, self[node].pid) for node, n in self.layanan[kunci].items()] for kunci in ('http', 'ukur')}
        atur['sambungan'] = [(self.lab_key, node, intf, nama) for node, intf, nama, _ in self.sambungan]
        atur['bgp'] = [(node, self[node].pid) for node in self.layanan.get('bgp', ())]
        if 'dns' in self.layanan:
            atur |= {'dns': self[self.layanan['dns']].pid, 'nama': nama_dns()}
        # pdeathsig: layanan ikut mati bila proses Lab mati mendadak.
        self._pelayan = subprocess.Popen(
            ['setpriv', '--pdeathsig', 'TERM', sys.executable, Path(__file__).with_name('jarkom_layanan.py')],
            stdin=subprocess.PIPE, stdout=subprocess.DEVNULL, text=True)
        self._pelayan.stdin.write(json.dumps(atur))
        self._pelayan.stdin.close()

    def stop(self):
        if self._pelayan:
            self._pelayan.kill()
            self._pelayan.wait()
            self._pelayan = None
        if self._penyimpan:
            self._berhenti.set()
            self._penyimpan.join()
            self._penyimpan = None
            self._simpan()
        super().stop()
        if self._kunci:
            self._kunci.close()
            self._kunci = None

    def _simpan_berkala(self):
        while not self._berhenti.wait(JEDA_SIMPAN):
            self._simpan()

    def keadaan(self):
        """Keadaan host, tunnel, dan VLAN yang tidak disimpan oleh FRR."""
        port = {}
        for nama in SWITCHES:
            hasil = subprocess.run(
                ['ovs-vsctl', '--timeout=5', '--format=json', '--data=json', '--columns=name,tag,trunks',
                 'list', 'port', *_ovs('list-ports', self.bridge_name(nama)).stdout.split()],
                capture_output=True, text=True, check=True)
            for intf, tag, trunks in json.loads(hasil.stdout)['data']:
                trunks = trunks[1] if isinstance(trunks, list) else [trunks]
                tag = None if isinstance(tag, list) else tag
                if trunks or tag is not None:
                    port[intf.removeprefix(f'{self.lab_key}-')] = {'tag': tag, 'trunks': trunks}
        return {'node': {n.name: perintah_node(n, n.name in ROUTERS) for n in self.hosts}, 'port': port}

    def _simpan(self):
        tujuan = Path(self.config_copy_dir, BERKAS_PERANGKAT)
        try:
            sementara = tujuan.with_suffix('.tmp')
            sementara.write_text(json.dumps(self.keadaan(), indent=1))
            os.replace(sementara, tujuan)
        except (OSError, ValueError, KeyError, subprocess.SubprocessError) as e:
            warn(f'*** Gagal menyimpan host, VLAN, dan tunnel: {e}\n')

    def _pulihkan(self):
        berkas = Path(self.config_copy_dir, BERKAS_PERANGKAT)
        if not berkas.exists():
            return
        gagal = []
        try:
            simpanan = json.loads(berkas.read_text())
            for nama, baris in simpanan['node'].items():
                if baris and (galat := _ip(self[nama], baris)):
                    gagal.append(f'{nama}: {galat}')
            for port, vlan in simpanan['port'].items():
                switch, intf = self[port.rsplit('-', 1)[0]], f'{self.lab_key}-{port}'
                if vlan['trunks']:
                    switch.set_trunk(intf, vlan['trunks'], native=vlan['tag'])
                else:
                    switch.set_access(intf, vlan['tag'])
        except (OSError, ValueError, KeyError, TypeError, AttributeError, subprocess.SubprocessError) as e:
            gagal.append(f'{type(e).__name__}: {e}')
        if gagal:
            # Simpanan berikutnya menimpa berkas ini, jadi versi yang gagal dipasang disisihkan.
            os.replace(berkas, berkas.with_suffix('.gagal.json'))
            self.startup_warnings += [f'Pemulihan perangkat, {g}' for g in gagal]
            warn(f'*** Sebagian perangkat gagal dipulihkan: {gagal}\n')


def build_as(x, frr_dir='./frr-config/jarkom-as/%(name)s'):
    """Bangun AS X. Router, host, dan VLAN sengaja kosong untuk praktikan.

    Args:
        x: Nomor AS, yaitu nomor kelompok dan oktet pertama alamatnya.
        frr_dir: Pola direktori konfigurasi FRR awal tiap router.
    """
    net = LabNet(f'as{x}', autoSetMacs=True)
    net.simpan_perangkat = True
    net.layanan = {'http': {'MATRIX': x, 'MEASUREMENT': x}, 'ukur': {'MATRIX': x}, 'dns': 'DNS'}
    dns = [f'198.{x}.0.2']

    info('*** Router dan host langsung\n')
    routers = {}
    for name in ROUTERS:
        routers[name] = net.addRouter(name, proto='OSPF,BGP', frr_dir=frr_dir)
    for name, router in routers.items():
        host = net.addHost(f'{name}-host', nameservers=dns)
        net.addLink(router, host, intfName1='host', intfName2=f'{name}router')

    info('*** Link internal\n')
    for a, b in LINKS:
        net.addLink(routers[a], routers[b],
                    intfName1=f'port_{b}', intfName2=f'port_{a}', **L3_LINK)

    info('*** Node layanan\n')
    for name, router, intf, subnet in layanan(x):
        node = net.addHost(name, defaultRoute=f'via {subnet}.1', nameservers=dns)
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
            host = net.addHost(f'H{vlan}-{switch}', nameservers=dns)
            net.addLink(host, switches[switch], intfName1=f'port_{switch}', **L2_LINK)

    info('*** Sambungan antar-AS\n')
    for router, peran, intf, _, _, lawan in antar_as(x):
        net.sambungkan(routers[router], intf, nama_sambungan(x, peran, lawan),
                       IXP_LINK if peran == 'ixp' else EXT_LINK)

    return net


def nama_sambungan(n, peran, lawan):
    """Nama Cross-connect di web: as3-as4 atau ixp81."""
    return f'ixp{lawan}' if peran == 'ixp' else f'as{min(n, lawan)}-as{max(n, lawan)}'


def build_internet():
    """Bangun AS di luar kelompok beserta semua IXP, sudah terkonfigurasi.

    Sesi ke AS kelompok dan semua IXP lewat Cross-connect. Konfigurasi selalu dibuat ulang
    saat Lab mulai.
    """
    net = LabNet('sim')
    host_sim = {f'AS{n}-host': n for n in SIMULASI}
    net.layanan = {'http': host_sim, 'ukur': host_sim, 'bgp': [f'AS{n}' for n in SIMULASI] + [f'RS{i}' for i in IXP]}
    router = {}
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
        net.sambungkan(net.addRouter(f'RS{i}', proto='BGP'), f'ixp_{i}', f'ixp{i}', IXP_LINK)
        net.konfigurasi_awal[f'RS{i}'] = route_server_conf(i)

    for n in SIMULASI:
        for peran, intf, _, _, lawan in hubungan(n):
            if peran == 'ixp' or lawan in KELOMPOK:
                net.sambungkan(router[n], intf, nama_sambungan(n, peran, lawan),
                               IXP_LINK if peran == 'ixp' else EXT_LINK)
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
