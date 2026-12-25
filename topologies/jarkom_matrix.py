"""Halaman web Matrix untuk browser, port 8051. Hanya membaca hasil ukur, tanpa login.

Berjalan di kontainer sendiri (lihat docker-compose.override.yml), terpisah dari Lab.
"""

from datetime import datetime, timedelta, timezone
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

from jarkom_kelas import KELAS, KELOMPOK, SEMUA_AS
from jarkom_layanan import JEDA, hasil_ukur, target

PORT = 8051
WIB = timezone(timedelta(hours=7))
# Kolom pertama tiap region diberi jarak dari region sebelumnya.
AWAL_REGION = {region[0] for region in KELAS['region'][1:]}
SEL = {True: ('ya', '✓', 'terjangkau'), False: ('tidak', '✕', 'tidak terjangkau'),
       None: ('mati', '?', 'Lab asal tidak menyala')}

HALAMAN = '''<!DOCTYPE html>
<html lang="id">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Matrix antar-AS, Jarkom TIF</title>
<style>
:root { color-scheme: light dark; --latar: #fff; --tinta: #191919; --redup: #666; --garis: #c2c2c2; --mati: #e7e7e7 }
@media (prefers-color-scheme: dark) {
  :root { --latar: #191919; --tinta: #efefef; --redup: #9c9c9c; --garis: #474747; --mati: #303030 }
}
body { margin: 0; padding: 24px; background: var(--latar); color: var(--tinta); font: 16px/1.5 system-ui, sans-serif }
main { max-width: 820px; margin: auto }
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
<h1>AS mana yang bisa menjangkau AS mana?</h1>
<p id="putus" role="status" hidden>Server tidak menjawab. Tabel ini mungkin sudah lama; halaman terus mencoba lagi.</p>
@ISI@
</main>
<script>
setInterval(async () => {
  const putus = document.getElementById('putus');
  try {
    const r = await fetch('/', { cache: 'no-store', signal: AbortSignal.timeout(10000) });
    if (!r.ok) throw new Error(r.status);
    const baru = new DOMParser().parseFromString(await r.text(), 'text/html').getElementById('isi');
    const gulir = document.querySelector('.gulir').scrollLeft;
    document.getElementById('isi').replaceWith(baru);
    document.querySelector('.gulir').scrollLeft = gulir;
    putus.hidden = true;
  } catch { putus.hidden = false; }
}, @JEDA@);
</script>
</body>
</html>
'''


def isi():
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
<div class="gulir" tabindex="0" role="region" aria-label="Tabel matrix">
<table>
<caption class="sr">Baris adalah AS asal, kolom adalah AS tujuan</caption>
<thead><tr><th scope="col">Dari \\ ke</th>{"".join(judul(m, "col", "kolom-baru" if m in AWAL_REGION else "") for m in SEMUA_AS)}</tr></thead>
<tbody>{"".join(baris)}</tbody>
</table>
</div>
<ul>{legenda}</ul>
<p class="redup">Baris adalah AS asal, kolom adalah AS tujuan. AS kelompok dicetak tebal.</p>
</div>'''


class Matrix(BaseHTTPRequestHandler):
    timeout = 10

    def do_GET(self):
        ada = self.path == '/'
        badan = (HALAMAN.replace('@ISI@', isi()).replace('@JEDA@', str(JEDA * 1000)) if ada
                 else 'Halaman tidak ada. Buka / untuk Matrix.\n').encode()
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
