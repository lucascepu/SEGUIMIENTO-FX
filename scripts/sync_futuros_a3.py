#!/usr/bin/env python3
"""Sincroniza ajustes DLR de A3 CEM2. Nunca usa ticks para el histórico."""
import argparse
import datetime as dt
import json
import math
import os
import re
import tempfile
import urllib.parse
import urllib.request
from pathlib import Path
from zoneinfo import ZoneInfo

BASE = "https://apicem.matbarofex.com.ar/api/v2/closing-prices"
SYMBOLS = "https://apicem.matbarofex.com.ar/api/v2/symbols"
EXPIRY_SOURCE = "A3 CEM2 /api/v2/symbols"
TZ = ZoneInfo("America/Argentina/Buenos_Aires")
MONTHS = "ENE FEB MAR ABR MAY JUN JUL AGO SEP OCT NOV DIC".split()
ROOT = Path(__file__).resolve().parents[1]
HISTORY = ROOT / "futurosHistorico.json"
SNAPSHOT = ROOT / "data/futuros-ultimo.json"

def contract_key(symbol):
    match = re.fullmatch(r"DLR(0[1-9]|1[0-2])(20\d{2})", symbol or "")
    if not match:
        return None
    month, year = int(match[1]), int(match[2])
    return f"{MONTHS[month-1]} {year % 100:02d}"

def key_month(key):
    month, year = key.split()
    return (2000 + int(year), MONTHS.index(month)+1)

def catalog_expiries(rows):
    """Mapea solo futuros DLR canónicos (no opciones, spreads ni ruedas duplicadas)."""
    result = {}
    for row in rows:
        key = contract_key(row.get("symbol"))
        if not key or row.get("securityType") != "FUT" or row.get("product") != "DLR":
            continue
        value = row.get("maturityDate")
        if not isinstance(value, str) or not re.fullmatch(r"\d{4}-\d{2}-\d{2}", value):
            raise ValueError(f"Vencimiento A3 inválido: {key}")
        dt.date.fromisoformat(value)
        # El mes del símbolo identifica el contrato, no obliga a que el vencimiento
        # caiga en ese mismo mes (A3 puede modificar la fecha).
        if key in result and result[key] != value:
            raise ValueError(f"Vencimientos A3 contradictorios: {key}")
        result[key] = value
    return result

def pull_expiries():
    """Catálogo oficial paginado; falla sin sustituir por un calendario estimado."""
    all_rows = []
    for page in range(1, 31):
        params = {"product": "DLR", "pageNum": page, "pageSize": 500}
        req = urllib.request.Request(SYMBOLS+"?"+urllib.parse.urlencode(params),
            headers={"Accept":"application/json", "User-Agent":"Seguimiento-FX-A3-CEM2/1.0"})
        with urllib.request.urlopen(req, timeout=30) as response:
            obj = json.load(response)
        rows = obj.get("data")
        total = obj.get("totalEntries")
        if not isinstance(rows, list) or type(total) is not int or total < 1 or obj.get("page") != page:
            raise ValueError("Catálogo A3 inválido")
        all_rows.extend(rows)
        if len(all_rows) == total:
            break
        if not rows or len(all_rows) > total:
            raise ValueError("Paginación de catálogo A3 inconsistente")
    else:
        raise ValueError("Límite de paginación del catálogo A3 alcanzado")
    expiries = catalog_expiries(all_rows)
    if not expiries:
        raise ValueError("Catálogo A3 sin futuros DLR")
    return expiries

def official_expiry(key, expiries):
    value = expiries.get(key)
    if value is None:
        raise ValueError(f"Vencimiento oficial A3 no disponible: {key}")
    return value

def chunks(start, end):
    current = start
    while current <= end:
        last = min(end, current + dt.timedelta(days=29))
        yield current, last
        current = last + dt.timedelta(days=1)

def pull(start, end):
    daily = {}
    for first, last in chunks(start, end):
        count = 0
        for page in range(1, 31):
            params = {"from": first.isoformat(), "to": last.isoformat(), "product": "DLR", "page": page, "pageSize": 500}
            req = urllib.request.Request(BASE+"?"+urllib.parse.urlencode(params), headers={"Accept":"application/json", "User-Agent":"Seguimiento-FX-A3-CEM2/1.0"})
            with urllib.request.urlopen(req, timeout=30) as response:
                obj = json.load(response)
            rows = obj["data"]
            if not isinstance(rows, list) or not isinstance(obj["totalEntries"], int):
                raise ValueError("Respuesta CEM2 inválida")
            count += len(rows)
            for row in rows:
                key = contract_key(row.get("symbol"))
                if not key or row.get("product") != "DLR" or row.get("optionType") is not None:
                    continue
                day = dt.date.fromisoformat(row["dateTime"][:10])
                if not first <= day <= last:
                    raise ValueError("Fecha devuelta fuera de rango")
                if key_month(key) < (day.year, day.month):
                    continue
                value = row.get("settlement")
                if value is None or isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value) or value <= 0:
                    continue
                record = daily.setdefault(day.isoformat(), {})
                if key in record:
                    raise ValueError(f"Contrato duplicado: {day} {key}")
                volume = row.get("volume")
                record[key] = {"settlement": value, "volume": volume if type(volume) in (int,float) and math.isfinite(volume) and volume >= 0 else None}
            if count >= obj["totalEntries"]:
                if count != obj["totalEntries"]:
                    raise ValueError("Recuento de página inconsistente")
                break
            if not rows:
                raise ValueError("Página vacía antes de terminar")
        else:
            raise ValueError("Límite de paginación alcanzado")
    return daily

def reconcile(history, daily, expiries):
    old_dates = history["dates"]
    if old_dates != sorted(set(old_dates)):
        raise ValueError("Fechas históricas desordenadas o duplicadas")
    old_keys = [k for k in history if k != "dates"]
    if any(len(history[k]) != len(old_dates) for k in old_keys):
        raise ValueError("Longitudes inconsistentes en histórico")
    # Una rueda incompleta no se guarda ni se interpreta como feriado.
    valid = {d: rows for d, rows in daily.items() if len(rows) >= 10}
    skipped = sorted(set(daily) - set(valid))
    all_dates = sorted(set(old_dates) | set(valid))
    all_keys = sorted(set(old_keys) | {k for rows in valid.values() for k in rows}, key=key_month)
    old_index = {d:i for i,d in enumerate(old_dates)}
    result = {"dates": all_dates}
    additions = 0
    conflicts = []
    for key in all_keys:
        values = []
        for d in all_dates:
            existing = history[key][old_index[d]] if key in history and d in old_index else None
            row = valid.get(d, {}).get(key)
            official = row["settlement"] if row else None
            if existing is not None:
                if official is not None and official != existing:
                    conflicts.append((d,key))
                values.append(existing)
            else:
                values.append(official)
                additions += official is not None
        result[key] = values
    latest = max(valid, default=None)
    snapshot = None
    if latest and latest >= old_dates[-1]:
        if any(d == latest for d,k in conflicts):
            raise ValueError("Diferencia con el histórico en la última rueda; se requiere auditoría.")
        current = valid[latest]
        # Si faltan contratos que seguían vigentes, no publicar una curva parcial.
        previous_dates = [d for d in all_dates if d < latest]
        if previous_dates:
            prev = previous_dates[-1]
            i = all_dates.index(prev)
            expected = {k for k in all_keys if result[k][i] is not None and
                        official_expiry(k, expiries) >= latest}
            missing = expected - set(current)
            if missing:
                raise ValueError("Última rueda incompleta: " + ", ".join(sorted(missing)))
        snapshot = {"date":latest,"source":"A3 Mercados · CEM2","kind":"settlement",
                    "expiry_source":EXPIRY_SOURCE,"contracts":{
            k: {**current[k],"expiry":official_expiry(k,expiries)} for k in sorted(current,key=key_month)
        }}
        if any(q["expiry"] < latest for q in snapshot["contracts"].values()):
            raise ValueError("Fecha de ajuste posterior al vencimiento oficial")
    return result, snapshot, {"additions":additions,"new_dates":len(set(all_dates)-set(old_dates)),
        "conflicts_preserved":len(conflicts),"skipped_partial":skipped,"latest":latest,
        "contracts":len(snapshot["contracts"]) if snapshot else 0}

def write_json(path, obj):
    # Reemplazo atómico: un fallo no deja un JSON truncado.
    path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile("w", dir=path.parent, encoding="utf-8", delete=False) as tmp:
        json.dump(obj,tmp,ensure_ascii=False,separators=(",",":"))
        tmp.write("\n")
        name = tmp.name
    os.replace(name,path)

def main():
    p = argparse.ArgumentParser()
    p.add_argument("--from-date", type=dt.date.fromisoformat)
    p.add_argument("--to-date", type=dt.date.fromisoformat)
    p.add_argument("--dry-run", action="store_true")
    args=p.parse_args()
    history=json.loads(HISTORY.read_text())
    holidays=json.loads((ROOT/"data/feriados-ar.json").read_text())["feriados"]
    now=dt.datetime.now(TZ)
    latest=dt.date.fromisoformat(history["dates"][-1])
    end=args.to_date or (now.date() if now.time() >= dt.time(15,30) else now.date()-dt.timedelta(days=1))
    start=args.from_date or (dt.date(2026,9,1) if not SNAPSHOT.exists() else min(latest-dt.timedelta(days=10),end))
    if start > end or (end-start).days > 180 or end > now.date():
        raise ValueError("Rango fuera de límites")
    daily=pull(start,end)
    expiries=pull_expiries()
    result,snapshot,summary=reconcile(history,daily,expiries)
    if snapshot:
        print("Vencimientos oficiales", json.dumps({k:q["expiry"] for k,q in snapshot["contracts"].items()},ensure_ascii=False))
    print("CEM2",json.dumps(summary,ensure_ascii=False))
    if not daily:
        print("Sin ajustes publicados en el rango; sin cambios.")
        return
    if summary["conflicts_preserved"]:
        print("Aviso: diferencias históricas conservadas; nunca se sobrescriben.")
    if end.weekday()<5 and end.isoformat() not in holidays and (not snapshot or snapshot["date"]<end.isoformat()):
        print("Aviso: la rueda esperada aún no está publicada/completa; reintento programado.")
    if args.dry_run:
        print("DRY RUN: no se escriben archivos.")
        return
    if result != history:
        write_json(HISTORY,result)
    if snapshot:
        prior=json.loads(SNAPSHOT.read_text()) if SNAPSHOT.exists() else None
        if not prior or (snapshot["date"]>=prior["date"] and snapshot!=prior):
            write_json(SNAPSHOT,snapshot)
    print("Sincronización terminada.")

if __name__=="__main__":
    main()
