#!/usr/bin/env python3
"""Sincroniza el array estatico hT de index.html con el feed de REM Tracker (fuente de verdad del techo).
La pagina ya pisa hT en runtime con el feed; esto mantiene el respaldo estatico (y el widget de Scriptable) al dia.
Uso: python3 scripts/sync_techo.py [ruta_feed.json]   (sin argumento descarga el feed de GitHub)"""
import sys, re, json, urllib.request
URL = 'https://raw.githubusercontent.com/lucascepu/rem-tracker/main/data/bandas-bcra.json'
try:
    raw = open(sys.argv[1], encoding='utf-8').read() if len(sys.argv) > 1 else urllib.request.urlopen(URL, timeout=30).read().decode()
    feed = json.loads(raw)
except Exception as e:
    print(f"sync_techo: feed no disponible ({e}), se omite"); sys.exit(0)
tech = {r['date']: r['techo'] for r in feed.get('official_daily', []) + feed.get('projected_daily', [])}
s = open('index.html', encoding='utf-8').read()
md = re.search(r"var hDates=\[(.*?)\];", s, re.S); mt = re.search(r"var hT=\[(.*?)\];", s, re.S)
dates = [x.strip().strip("'") for x in md.group(1).split(',')]; ht = [x.strip() for x in mt.group(1).split(',')]
assert len(dates) == len(ht)
n = 0
for i, d in enumerate(dates):
    if d in tech:
        v = f"{round(tech[d], 2)}"
        if ht[i] != v and (ht[i] == 'null' or abs(float(ht[i]) - float(v)) > 0.004): ht[i] = v; n += 1
if n:
    s = s.replace(mt.group(0), "var hT=[%s];" % ','.join(ht), 1)
    open('index.html', 'w', encoding='utf-8').write(s)
print(f"sync_techo: {n} valores de techo actualizados")
