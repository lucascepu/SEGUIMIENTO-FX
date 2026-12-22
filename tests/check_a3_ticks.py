"""Prueba de contrato: comprobar orden descendente del endpoint con muestra real."""
import datetime as dt
import json
import urllib.parse
import urllib.request
from zoneinfo import ZoneInfo
now=dt.datetime.now(ZoneInfo("America/Argentina/Buenos_Aires"))
day=now.date()-dt.timedelta(days=1)
if now.time()>=dt.time(15,30): day=now.date()
while day.weekday()>=5: day-=dt.timedelta(days=1)
base="https://apicem.matbarofex.com.ar/api/v2/tick-prices"
symbol=f"DLR{day.month:02d}{day.year}"
params={"symbol":symbol,"from":day.isoformat()+"T00:00:00.000Z","to":day.isoformat()+"T23:59:59.999Z","pageSize":3,"page":1,"sort":"dateTime","sortDir":"desc"}
def request(params):
    with urllib.request.urlopen(base+"?"+urllib.parse.urlencode(params),timeout=20) as r:
        return json.load(r)
o=request(params)
if not o["data"]:
    raise RuntimeError("No hay ticks en la rueda de prueba")
asc={**params,"sortDir":"asc","pageSize":500}
allrows=[]
for page in range(1,21):
    asc["page"]=page
    a=request(asc)
    allrows.extend(a["data"])
    if len(allrows)>=a["totalEntries"]: break
assert allrows and len(allrows)==a["totalEntries"]
latest=max(r["dateTime"] for r in allrows)
assert max(r["dateTime"] for r in o["data"])==latest, "Orden descendente incorrecto"
print("Ticks: orden descendente validado",day,symbol,"registros",len(allrows))
