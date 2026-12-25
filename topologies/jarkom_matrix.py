"""Halaman web Matrix dan looking glass, port 8051. Hanya membaca hasil dari Lab, tanpa login.

Berjalan di kontainer sendiri (lihat docker-compose.override.yml), terpisah dari Lab.
"""

import html
from datetime import datetime, timedelta, timezone
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

from jarkom_kelas import IXP, KELAS, KELOMPOK, SEMUA_AS, SIMULASI, hubungan
from jarkom_layanan import JEDA, PERINTAH_BGP, hasil_ukur, target

PORT = 8051
WIB = timezone(timedelta(hours=7))
# Kolom pertama tiap region diberi jarak dari region sebelumnya.
AWAL_REGION = {region[0] for region in KELAS['region'][1:]}
SEL = {True: ('ya', '✓', 'terjangkau'), False: ('tidak', '✕', 'tidak terjangkau'),
       None: ('mati', '?', 'Lab asal tidak menyala')}

PENYEDIA = {p for p, _ in KELAS['provider_customer']}
ROUTER = {'Tier1': [f'AS{n}' for n in SIMULASI if n in PENYEDIA],
          'Stub': [f'AS{n}' for n in SIMULASI if n not in PENYEDIA],
          'Route server': [f'RS{i}' for i in IXP]}
SEMUA_ROUTER = [r for daftar in ROUTER.values() for r in daftar]

HALAMAN = '''<!DOCTYPE html>
<html lang="id">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>@JUDUL@, Jarkom TIF</title>
<style>
:root { color-scheme: light dark; --latar: #fff; --tinta: #191919; --redup: #666; --garis: #c2c2c2; --mati: #e7e7e7 }
@media (prefers-color-scheme: dark) {
  :root { --latar: #191919; --tinta: #efefef; --redup: #9c9c9c; --garis: #474747; --mati: #303030 }
}
body { margin: 0; padding: 24px; background: var(--latar); color: var(--tinta); font: 16px/1.5 system-ui, sans-serif }
main { max-width: 820px; margin: auto }
nav { margin-bottom: 20px }
nav a, .router a { display: inline-block; padding: 6px 0; margin-right: 20px; color: inherit }
a[aria-current] { font-weight: 700; text-decoration: none; border-bottom: 3px solid }
.router { margin: 12px 0 20px }
.router div { display: flex; flex-wrap: wrap; align-items: baseline }
.router span { width: 110px; color: var(--redup) }
h2 { margin: 24px 0 4px; font-size: 18px }
pre { margin: 0; padding: 12px; overflow-x: auto; border: 1px solid var(--garis); border-radius: 4px; font: 14px/1.45 ui-monospace, Consolas, monospace }
summary { margin-top: 24px; padding: 6px 0; cursor: pointer; font-weight: 700 }
h1 { margin: 0 0 4px; font-size: 26px; line-height: 1.25 }
p { margin: 0 0 12px }
.redup { color: var(--redup) }
.gulir { overflow-x: auto; margin: 20px 0 12px }
table { border-collapse: separate; border-spacing: 2px; width: 100%; min-width: 600px; font-variant-numeric: tabular-nums }
th { font-weight: 400; color: var(--redup); padding: 4px 6px; white-space: nowrap }
th.kelompok { font-weight: 700; color: var(--tinta) }
tbody th { text-align: right }
td { height: 40px; min-width: 36px; padding: 0; text-align: center; font-size: 20px; font-weight: 700; border-radius: 4px }
td.ya, .contoh.ya { background-color: #0aac23; color: #fff }
td.tidak, .contoh.tidak { background-color: #dc3c3d; color: #fff }
td.mati, .contoh.mati { background-color: var(--mati); color: var(--redup) }
.kolom-baru { border-left: 14px solid transparent; background-clip: padding-box }
.baris-baru > * { border-top: 14px solid transparent; background-clip: padding-box }
ul { display: flex; flex-wrap: wrap; gap: 8px 24px; margin: 0 0 12px; padding: 0; list-style: none }
.contoh { display: inline-block; width: 24px; margin-right: 8px; border-radius: 4px; text-align: center; font-weight: 700 }
.sr { position: absolute; width: 1px; height: 1px; overflow: hidden; clip-path: inset(50%) }
#putus { margin-top: 12px; padding: 8px 12px; border: 1px solid var(--garis); border-radius: 4px }
</style>
</head>
<body>
<main>
<nav aria-label="Halaman">@NAV@</nav>
<h1>@H1@</h1>
<p id="putus" role="status" hidden>Server tidak menjawab. Data ini mungkin sudah lama; halaman terus mencoba lagi.</p>
@ISI@
</main>
<script>
setInterval(async () => {
  if (String(getSelection())) return; // jangan mengganggu teks yang sedang disalin
  const putus = document.getElementById('putus');
  try {
    const r = await fetch(location.pathname, { cache: 'no-store', signal: AbortSignal.timeout(10000) });
    if (!r.ok) throw new Error(r.status);
    const baru = new DOMParser().parseFromString(await r.text(), 'text/html').getElementById('isi');
    const lama = document.getElementById('isi'), geser = '.gulir, pre';
    const posisi = [...lama.querySelectorAll(geser)].map(e => [e.scrollLeft, e.scrollTop]);
    const buka = lama.querySelector('details')?.open, fokus = lama.contains(document.activeElement) && document.activeElement.id;
    if (buka) baru.querySelector('details')?.setAttribute('open', '');
    lama.replaceWith(baru);
    baru.querySelectorAll(geser).forEach((e, i) => posisi[i] && e.scrollTo(...posisi[i]));
    if (fokus) document.getElementById(fokus)?.focus({ preventScroll: true });
    putus.hidden = true;
  } catch { putus.hidden = false; }
}, @JEDA@);
</script>
</body>
</html>
'''


def isi_matrix():
    hasil = {n: hasil_ukur(n) for n in SEMUA_AS}
    judul = lambda n, arah, lain='': (f'<th scope="{arah}" class="{"kelompok " if n in KELOMPOK else ""}{lain}">'
                                      f'{"AS " if arah == "row" else ""}{n}</th>')
    baris = []
    for n in SEMUA_AS:
        sel = []
        for m in SEMUA_AS:
            warna, tanda, arti = SEL[None if hasil[n] is None else target(m) in hasil[n]]
            sel.append(f'<td class="{warna}{" kolom-baru" if m in AWAL_REGION else ""}" '
                       f'title="AS {n} ke AS {m} ({target(m)}): {arti}">'
                       f'<span aria-hidden="true">{tanda}</span><span class="sr">{arti}</span></td>')
        baris.append(f'<tr{" class=baris-baru" if n in AWAL_REGION else ""}>{judul(n, "row")}{"".join(sel)}</tr>')
    pasangan = [target(m) in (hasil[n] or ()) for n in SEMUA_AS for m in SEMUA_AS if m != n]
    mati = [f'AS {n}' for n in SEMUA_AS if hasil[n] is None]
    legenda = ''.join(f'<li><span class="contoh {w}" aria-hidden="true">{t}</span>{a[0].upper() + a[1:]}</li>'
                      for w, t, a in SEL.values())
    return f'''<div id="isi">
<p>{sum(pasangan)} dari {len(pasangan)} pasangan AS terjangkau.{f" Lab belum menyala: {', '.join(mati)}." if mati else ""}</p>
<p class="redup">Dimuat pukul {datetime.now(WIB):%H:%M:%S} WIB, diperbarui sendiri tiap {JEDA} detik.</p>
<div class="gulir" id="tabel" tabindex="0" role="region" aria-label="Tabel matrix">
<table>
<caption class="sr">Baris adalah AS asal, kolom adalah AS tujuan</caption>
<thead><tr><th scope="col">Dari \\ ke</th>{"".join(judul(m, "col", "kolom-baru" if m in AWAL_REGION else "") for m in SEMUA_AS)}</tr></thead>
<tbody>{"".join(baris)}</tbody>
</table>
</div>
<ul>{legenda}</ul>
<p class="redup">Baris adalah AS asal, kolom adalah AS tujuan. AS kelompok dicetak tebal.</p>
</div>'''


def isi_bgp(router):
    nomor = int(router[2:])
    if router.startswith('AS'):
        tentang = 'Tetangga: ' + ', '.join(f'IXP {m}' if peran == 'ixp' else f'AS {m} ({peran})'
                                           for peran, _, _, _, m in hubungan(nomor))
    else:
        tentang = f'Peserta IXP {nomor}: ' + ', '.join(f'AS {m}' for m in IXP[nomor])
    hasil = hasil_ukur(f'bgp-{router}')
    if hasil is None:
        data = '<p>Lab pengajar (Jarkom TIF: Internet) tidak menyala atau baru dinyalakan. Data muncul sekitar satu menit setelah Lab siap.</p>'
    else:
        tabel, ringkas, rinci = (
            f'<pre id="{i}" tabindex="0" aria-label="{p}">{html.escape(teks.strip())}</pre>'
            for i, p, teks in zip(('tabel', 'ringkas', 'rinci'), PERINTAH_BGP, hasil))
        data = f'''<h2>Tabel BGP</h2>
<p class="redup">Tanda *> adalah jalur terbaik. Path berisi AS yang dilewati, dari yang terdekat sampai AS asal.</p>
{tabel}
<h2>Sesi dengan tetangga</h2>
<p class="redup">Angka di State/PfxRcd berarti sesi aktif. Tulisan seperti Active atau Connect berarti belum terbentuk.</p>
{ringkas}
<details><summary id="buka">Rincian tiap rute, termasuk community</summary>
{rinci}
</details>'''
    return f'''<div id="isi">
<p>{tentang}.</p>
<p class="redup">Dimuat pukul {datetime.now(WIB):%H:%M:%S} WIB, diperbarui sendiri tiap {JEDA} detik.</p>
{data}
</div>'''


def tautan(ke, teks, aktif):
    return f'<a href="{ke}"{" aria-current=page" if aktif else ""}>{teks}</a>'


def halaman(path):
    """HTML untuk path, atau None bila tidak ada."""
    router = {'/bgp': SEMUA_ROUTER[0], **{f'/bgp/{r}': r for r in SEMUA_ROUTER}}.get(path)
    if path != '/' and not router:
        return None
    if router:
        judul = h1 = f'Looking glass {router}'
        pilihan = ''.join(f'<div><span>{grup}</span>{"".join(tautan(f"/bgp/{r}", r, r == router) for r in daftar)}</div>'
                          for grup, daftar in ROUTER.items())
        isi = f'<nav class="router" aria-label="Router">{pilihan}</nav>\n{isi_bgp(router)}'
    else:
        judul, h1, isi = 'Matrix antar-AS', 'AS mana yang bisa menjangkau AS mana?', isi_matrix()
    nav = tautan('/', 'Matrix', not router) + tautan('/bgp', 'Looking glass', bool(router))
    # @ISI@ terakhir, karena memuat teks dari router.
    return (HALAMAN.replace('@JEDA@', str(JEDA * 1000)).replace('@JUDUL@', judul)
            .replace('@NAV@', nav).replace('@H1@', h1).replace('@ISI@', isi))


class Matrix(BaseHTTPRequestHandler):
    timeout = 10

    def do_GET(self):
        isi = halaman(self.path)
        ada = isi is not None
        badan = (isi if ada else 'Halaman tidak ada. Buka / untuk Matrix atau /bgp untuk looking glass.\n').encode()
        self.send_response(200 if ada else 404)
        self.send_header('Content-Type', f'text/{"html" if ada else "plain"}; charset=utf-8')
        self.send_header('Content-Length', str(len(badan)))
        self.send_header('Cache-Control', 'no-store')
        self.end_headers()
        self.wfile.write(badan)

    def log_message(self, *_):
        pass


if __name__ == '__main__':
    ThreadingHTTPServer(('', PORT), Matrix).serve_forever()
