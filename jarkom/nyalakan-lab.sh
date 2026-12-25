#!/usr/bin/env bash
# Nyalakan Lab pengajar dan semua Lab kelompok dari akunnya masing-masing. Lab yang sudah menyala dilewati.
# Pekerjaan kelompok yang tersimpan dipasang kembali, sama seperti Start biasa di web.
#
#   bash nyalakan-lab.sh
#
# Dijalankan otomatis setelah VM menyala, lewat crontab -e:
#   @reboot bash $HOME/mininet-iplab/jarkom/nyalakan-lab.sh >> $HOME/nyalakan-lab.log 2>&1
set -euo pipefail

WADAH=mininet-iplab
date '+%F %T %Z'
# Saat boot, Docker dan web butuh waktu. Tunggu paling lama 5 menit.
for _ in $(seq 100); do
  if docker exec "$WADAH" curl -fs -o /dev/null -m 5 http://127.0.0.1:8050/ 2> /dev/null; then siap=1; break; fi
  sleep 3
done
[ "${siap:-}" ] || { echo "GAGAL: web lab tidak menjawab setelah 5 menit." >&2; exit 1; }

docker exec -i "$WADAH" python3 - <<'PY'
import base64, json, sys
import urllib.error, urllib.request as u
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

DASAR = Path('/mininet-iplab')
API = 'http://127.0.0.1:8050/api'
env = dict(b.strip().split('=', 1) for b in (DASAR / '.env').read_text().splitlines() if '=' in b and b[0] != '#')
sandi = {nama: s for nama, s, *_ in (a.split(':') for a in env['MNIPLAB_USERS'].split(','))}
kelompok = json.loads((DASAR / 'classes/jarkom-kelas.json').read_text())['kelompok']


def nyalakan(pasangan):
    akun, lab = pasangan
    try:
        kunci = base64.b64encode(f'{akun}:{sandi[akun]}'.encode()).decode()
        masuk = u.urlopen(u.Request(f'{API}/login', method='POST', headers={'Authorization': f'Basic {kunci}'}), timeout=30)
        kepala = {'Cookie': masuk.headers['Set-Cookie'].split(';')[0], 'Content-Type': 'application/json'}

        def api(jalur, data=None):
            isi = None if data is None else json.dumps(data).encode()
            return json.load(u.urlopen(u.Request(API + jalur, data=isi, headers=kepala), timeout=200))
        if api('/status').get('running'):
            return True, f'{lab}: sudah menyala'
        api('/labs', {'example_id': lab})
        jadi = bool(api('/status').get('running'))
        return jadi, f"{lab}: {'menyala' if jadi else 'GAGAL menyala'}"
    except KeyError as e:
        return False, f'{lab}: GAGAL, akun {e} tidak ada di .env'
    except urllib.error.HTTPError as e:
        return False, f'{lab}: GAGAL, HTTP {e.code} {e.read().decode(errors="replace")[:200]}'
    except OSError as e:
        return False, f'{lab}: GAGAL, {e}'


daftar = [('admin', 'jarkom-internet'), *((f'kelompok{x}', f'jarkom-as{x}') for x in kelompok)]
with ThreadPoolExecutor() as p:
    hasil = list(p.map(nyalakan, daftar))
print('\n'.join(teks for _, teks in hasil))
sys.exit(not all(ok for ok, _ in hasil))
PY
