"""Prueba de contrato: verificar qué página contiene la última operación."""
import json
import urllib.parse
import urllib.request
import urllib.error
# Rueda de control ya conciliada con el histórico.
base="https://apicem.matbarofex.com.ar/api/v2/tick-prices"
params={"symbol":"DLR122026","from":"2026-12-21T00:00:00.000Z","to":"2026-12-21T23:59:59.999Z","pageSize":500,"page":1}
def request(params):
    req=urllib.request.Request(base+"?"+urllib.parse.urlencode(params),headers={"Accept":"application/json","User-Agent":"Seguimiento-FX-CEM2/1.0"})
    try:
        with urllib.request.urlopen(req,timeout=20) as r:
            return json.load(r)
    except urllib.error.HTTPError as e:
        print("HTTP",e.code,e.read(400).decode(errors="replace"))
        raise
first=request(params)
assert first["data"],"No hay operaciones"
pages=(first["totalEntries"]+first["pageSize"]-1)//first["pageSize"]
tail=request({**params,"page":pages}) if pages>1 else first
allrows=[]
for page in range(1,pages+1):
    allrows.extend(request({**params,"page":page})["data"])
assert len(allrows)==first["totalEntries"]
assert max(r["dateTime"] for r in tail["data"])==max(r["dateTime"] for r in allrows), "Última operación ausente de la última página"
print("Ticks: última página validada, operaciones",len(allrows),"páginas",pages)
