#!/usr/bin/env python3
"""
auto_update_fx.py — Obtiene el TC y actualiza index.html
Uso:
  python3 scripts/auto_update_fx.py [fecha] [--source criptoya|mae] [--force]

--source criptoya : usa criptoya.com (default)
--source mae      : usa API MAE (requiere MAE_API_KEY)
--force           : sobreescribe aunque ya haya valor hoy
"""
import sys, os, json, datetime, urllib.request, urllib.parse, subprocess

# ── Parsear args ─────────────────────────────────────────────────────────────
args = sys.argv[1:]
FORCE  = '--force' in args;  args = [a for a in args if a != '--force']
source = 'criptoya'
if '--source' in args:
    idx = args.index('--source')
    source = args[idx+1]
    args = args[:idx] + args[idx+2:]

fecha_arg = args[0] if args else None

if fecha_arg:
    raw = fecha_arg.replace("-", "")
    fecha = datetime.date(int(raw[:4]), int(raw[4:6]), int(raw[6:]))
else:
    fecha = (datetime.datetime.utcnow() - datetime.timedelta(hours=3)).date()

fecha_iso = fecha.strftime("%Y-%m-%d")
print(f"[auto_update_fx] Fecha: {fecha_iso}, fuente: {source}, force: {FORCE}")

# ── Obtener precio ────────────────────────────────────────────────────────────
if source == 'mae':
    api_key = os.environ.get("MAE_API_KEY", "")
    if not api_key:
        print("ERROR: MAE_API_KEY no definida")
        sys.exit(1)
    payload = json.dumps({"fechaDesde": fecha_iso, "fechaHasta": fecha_iso})
    url = ("https://api.marketdata.mae.com.ar/api/mercado/titulo/historicoforex"
           "?oTitulo=" + urllib.parse.quote(payload))
    print(f"[auto_update_fx] Llamando API MAE...")
    try:
        req = urllib.request.Request(url, headers={"x-api-key": api_key})
        with urllib.request.urlopen(req, timeout=15) as resp:
            data = json.loads(resp.read())
    except Exception as e:
        print(f"ERROR MAE: {e}"); sys.exit(1)
    siopel = None
    try:  # diagnostico permanente: todas las filas UST$T que trae MAE ese dia (segmento / plazo / precio)
        for dia in data:
            for det in dia.get("details", []):
                if det.get("ticker") == "UST$T":
                    print("[diag] UST$T:", {k: det.get(k) for k in ("codigoSegmento","plazo","precioCierre","precioApertura","precioMaximo","precioMinimo","volumen","montoOperado","cantidadOperaciones") if k in det}, "| claves:", sorted(det.keys())[:20])
    except Exception as e:
        print(f"[diag] no se pudo listar UST$T: {e}")
    # Desde el 06-nov-2026 MAE dejo de informar UST$T con plazo 000 (contado inmediato) y el spot del
    # segmento M figura con plazo 001 (24 hs). Se prefiere 000 (serie historica) y, si no esta, se usa 001.
    plazo_usado = None
    for plazo_buscado in ("000", "001"):
        for dia in data:
            for det in dia.get("details", []):
                if det.get("ticker")=="UST$T" and det.get("codigoSegmento")=="M" and det.get("plazo")==plazo_buscado:
                    siopel = round(float(det.get("precioCierre")), 2); plazo_usado = plazo_buscado; break
            if siopel: break
        if siopel: break
    if siopel and plazo_usado != "000":
        print(f"[auto_update_fx] AVISO: MAE no informa UST$T plazo 000; se usa plazo {plazo_usado} (24 hs)")
    if not siopel:
        # Diagnostico: que devolvio MAE realmente (para distinguir "sin datos del dia" de "cambio de ticker/segmento/plazo")
        try:
            print(f"[diag] MAE tipo={type(data).__name__} dias={len(data) if hasattr(data,'__len__') else '?'}")
            combos = sorted({(str(d.get("ticker")), str(d.get("codigoSegmento")), str(d.get("plazo")))
                             for dia in (data if isinstance(data, list) else []) for d in dia.get("details", [])})
            print(f"[diag] MAE combinaciones (ticker, segmento, plazo): {len(combos)}")
            print("[diag] MAE tickers USD/UST:", [c for c in combos if "UST" in c[0] or "USD" in c[0] or "DOL" in c[0].upper()][:20])
            print("[diag] MAE primeras 12:", combos[:12])
            if not combos:
                print("[diag] MAE respuesta cruda (400 car.):", json.dumps(data, ensure_ascii=False)[:400])
        except Exception as e:
            print(f"[diag] no se pudo resumir la respuesta de MAE: {e}")
        print("ERROR: UST$T no encontrado en MAE"); sys.exit(1)
    print(f"[auto_update_fx] TC MAE: {siopel}")
else:  # criptoya
    print(f"[auto_update_fx] Llamando criptoya...")
    try:
        req = urllib.request.Request(
            'https://criptoya.com/api/dolar',
            headers={"User-Agent": "Mozilla/5.0", "Accept": "application/json"}
        )
        with urllib.request.urlopen(req, timeout=15) as resp:
            data = json.loads(resp.read())
    except Exception as e:
        print(f"ERROR criptoya: {e}"); sys.exit(1)
    m = data.get("mayorista")
    if not m:
        print("ERROR: campo mayorista no encontrado"); sys.exit(1)
    siopel = round(float(m["price"] if isinstance(m, dict) else m), 2)
    print(f"[auto_update_fx] TC criptoya: {siopel}")

    # MEP/CCL se concilian por separado con cierres de referencia de Ámbito.

# ── Validar ───────────────────────────────────────────────────────────────────
if not (1000 < siopel < 5000):
    print(f"ERROR: valor {siopel} fuera de rango"); sys.exit(1)

# ── Ejecutar update ───────────────────────────────────────────────────────────
cmd = [sys.executable, "update_fx_diario.py", str(siopel), fecha_iso]
if FORCE:
    cmd.append('--force')
cmd.append('--insertar-dia')  # si la rueda no esta en el calendario y no es feriado, la agrega
print(f"[auto_update_fx] Ejecutando: {' '.join(cmd)}")
result = subprocess.run(cmd)
sys.exit(result.returncode)
