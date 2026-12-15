#!/usr/bin/env python3
"""Carga MEP/CCL (Referencia de Ambito) de fechas pasadas faltantes, insertando en orden en hDatesMC/hMEP/hCCL.
Uso: python3 scripts/backfill_mepccl.py 2026-12-01,2026-12-02"""
import sys, re, json, datetime, urllib.request, urllib.parse

def ref(ind, f):
    dmy = f.strftime("%d-%m-%Y")
    url = f"https://mercados.ambito.com/{ind}/historico-general/{dmy}/{dmy}"
    try:
        req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0", "Accept": "application/json"})
        rows = json.loads(urllib.request.urlopen(req, timeout=15).read())
    except Exception as e:
        print(f"AVISO {ind} {dmy}: {e}"); return None
    print(f'DEBUG {ind} {dmy}: {str(rows)[:160]}')
    for r in rows[1:]:
        if len(r) >= 2 and r[0].replace('/', '-') == dmy:
            try:
                return round(float(r[1].replace('.', '').replace(',', '.')), 2)
            except (ValueError, TypeError, AttributeError):
                return None
    return None

if sys.argv[1].startswith('MAE:'):
    import os
    _, a, b = sys.argv[1].split(':')
    d0 = datetime.date.fromisoformat(a); d1 = datetime.date.fromisoformat(b)
    out = {}
    x = d0
    while x <= d1:
        y = min(x + datetime.timedelta(days=30), d1)
        payload = json.dumps({"fechaDesde": x.isoformat(), "fechaHasta": y.isoformat()})
        url = "https://api.marketdata.mae.com.ar/api/mercado/titulo/historicoforex?oTitulo=" + urllib.parse.quote(payload)
        try:
            data = json.loads(urllib.request.urlopen(urllib.request.Request(url, headers={"x-api-key": os.environ["MAE_API_KEY"]}), timeout=60).read())
            for dia in data if isinstance(data, list) else []:
                f = str(dia.get('fecha', dia.get('fechaConcertacion', '')))[:10]
                for d in dia.get('details', []):
                    if d.get('ticker') == 'UST$T' and d.get('precioCierre') and d.get('codigoSegmento') == 'M':
                        out.setdefault(f, {})[str(d.get('plazo', d.get('codigoPlazo')))] = d['precioCierre']
        except Exception as e:
            print(f"MAE aviso {x}..{y}: {e}")
        x = y + datetime.timedelta(days=1)
    json.dump(out, open('data/mae_dump.json', 'w'), indent=0, sort_keys=True)
    print('MAE dias', len(out), list(out.items())[:2])
    sys.exit(0)

if sys.argv[1].startswith('DUMP:'):
    _, a, b = sys.argv[1].split(':')
    d0 = datetime.datetime.strptime(a, '%d-%m-%Y').date(); d1 = datetime.datetime.strptime(b, '%d-%m-%Y').date()
    out = {'mep': {}, 'ccl': {}}
    for ind, k in (('dolarrava/mep', 'mep'), ('dolarrava/cl', 'ccl')):
        x = d0
        while x <= d1:
            y = min(x + datetime.timedelta(days=60), d1)
            url = f"https://mercados.ambito.com/{ind}/historico-general/{x.strftime('%d-%m-%Y')}/{y.strftime('%d-%m-%Y')}"
            try:
                req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0", "Accept": "application/json"})
                rows = json.loads(urllib.request.urlopen(req, timeout=30).read())
                for r in rows[1:]:
                    out[k][datetime.datetime.strptime(r[0], '%d/%m/%Y').date().isoformat()] = round(float(r[1].replace('.', '').replace(',', '.')), 2)
            except Exception as e:
                print(f"DUMP aviso {ind} {x}..{y}: {e}")
            x = y + datetime.timedelta(days=1)
    json.dump(out, open('data/ambito_ref_dump.json', 'w'), indent=0, sort_keys=True)
    print('DUMP', {k: len(v) for k, v in out.items()})
    sys.exit(0)

if sys.argv[1].startswith('DIAG:'):
    _, a, b = sys.argv[1].split(':')
    for ind in ('dolarrava/mep', 'dolarrava/cl', 'mep', 'cl'):
        url = f"https://mercados.ambito.com/{ind}/historico-general/{a}/{b}"
        try:
            req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0", "Accept": "application/json"})
            rows = json.loads(urllib.request.urlopen(req, timeout=15).read())
            print(f"DIAG {ind}: {len(rows)} filas; ult: {rows[-3:] if len(rows) > 1 else rows}; primeras: {rows[:3]}")
        except Exception as e:
            print(f"DIAG {ind}: error {e}")
    sys.exit(0)

# Modo automático: conciliar cierres de ruedas recientes independientemente de SIOPEL.
# No consultar precios en vivo ni completar con otras fuentes.
from zoneinfo import ZoneInfo
import math
now = datetime.datetime.now(ZoneInfo("America/Argentina/Buenos_Aires"))
today = now.date()
fer = json.load(open('data/feriados-ar.json', encoding='utf-8'))['feriados']
automatic = sys.argv[1] == 'RECONCILE'
if automatic:
    dates = []
    day = today
    while len(dates) < 5:
        if day.weekday() < 5 and day.isoformat() not in fer and (day < today or now.hour >= 20):
            dates.append(day.isoformat())
        day -= datetime.timedelta(days=1)
    dates.sort()
else:
    dates = sorted(set(x.strip() for x in sys.argv[1].split(',') if x.strip()))

s = open('index.html', encoding='utf-8').read()
def span(n):
    m = re.search(r'var\s+' + n + r'\s*=\s*\[(.*?)\];', s, re.S)
    if not m:
        raise ValueError('Serie inexistente: ' + n)
    return m.start(1), m.end(1), m.group(1).split(',')

names = ('hDatesMC', 'hMEP', 'hCCL')
original = [span(n)[2] for n in names]
dts = [x.strip().strip("'") for x in original[0]]
if len(set(map(len, original))) != 1 or dts != sorted(set(dts)):
    raise ValueError('Series MEP/CCL desalineadas o fechas duplicadas')
records = dict(zip(dts, zip(original[1], original[2])))
changed = 0
pending = []
for iso in dates:
    f = datetime.date.fromisoformat(iso)
    if f > today or (f == today and now.hour < 20) or f.weekday() >= 5 or iso in fer:
        print(f"{iso}: fuera de ventana de cierre, se omite")
        continue
    mep, ccl = ref("dolarrava/mep", f), ref("dolarrava/cl", f)
    if not all(isinstance(v, (float, int)) and math.isfinite(v) and v > 0 for v in (mep, ccl)):
        print(f"{iso}: sin ambas referencias publicadas; se conserva el histórico")
        pending.append(iso)
        continue
    old = records.get(iso)
    new = (str(mep), str(ccl))
    if old is None or any(float(x) != float(y) for x, y in zip(old, new)):
        records[iso] = new
        changed += 1
        print(f"{iso}: {old} -> MEP {mep} CCL {ccl} (Ámbito cierre)")
    else:
        print(f"{iso}: cierre conciliado sin diferencias")

if changed:
    keys = sorted(records)
    for n, vals in zip(names, ([repr(k) for k in keys], [records[k][0] for k in keys], [records[k][1] for k in keys])):
        a0, a1, _ = span(n)
        s = s[:a0] + ','.join(vals) + s[a1:]
    open('index.html', 'w', encoding='utf-8').write(s)
print(f"Conciliación MEP/CCL: {changed} modificados; pendientes: {', '.join(pending) or 'ninguno'}")
