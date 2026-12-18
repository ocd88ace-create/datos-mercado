#!/usr/bin/env python3
"""Actualiza los CSV de data/ con los cierres nuevos de Yahoo Finance (y FRED para el Nasdaq-100).

Uso: python3 scripts/actualizar.py
- Descarga solo los últimos ~40 días de cada activo.
- Si hay solape, reescala los datos nuevos al nivel de los antiguos (el precio ajustado de los ETF
  cambia con cada dividendo) y añade las fechas que faltan.
- Descarta la barra del día en curso si el mercado sigue abierto.
- Escribe data/meta.json con la fecha de la última actualización y el último cierre de cada activo.
"""
import csv, datetime, json, os, subprocess, sys, time, urllib.parse

RAIZ = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ACTIVOS = {"NDX": "^NDX", "MXWO": "^990100-USD-STRD", "SPX": "^GSPC", "SX5E": "^STOXX50E", "IBEX": "^IBEX", "DAX": "^GDAXI",
           "N225": "^N225", "URTH": "URTH", "EEM": "EEM", "GLD": "GLD", "TLT": "TLT"}
UA = "Mozilla/5.0"

def curl(url):
    r = subprocess.run(["curl", "-s", "-m", "60", "-A", UA, url], capture_output=True, text=True)
    return r.stdout

def yahoo(sym, p1):
    u = ("https://query1.finance.yahoo.com/v8/finance/chart/%s?period1=%d&period2=%d&interval=1d&events=div%%2Csplit"
         % (urllib.parse.quote(sym, safe=""), p1, int(time.time()) + 86400))
    j = json.loads(curl(u))["chart"]["result"][0]
    m, ts = j["meta"], j["timestamp"]
    q = j["indicators"]["quote"][0]["close"]
    adj = (j["indicators"].get("adjclose") or [{}])[0].get("adjclose")
    off = m.get("gmtoffset", 0)
    filas = {}
    for i, t in enumerate(ts):
        c = adj[i] if adj and adj[i] is not None else q[i]
        if c and c > 0:
            d = datetime.datetime.fromtimestamp(t + off, datetime.timezone.utc).strftime("%Y-%m-%d")
            filas[d] = c
    out = sorted(filas.items())
    cp = (m.get("currentTradingPeriod") or {}).get("regular")
    if cp and cp["start"] <= time.time() < cp["end"] and out:
        out.pop()
    return out

def fred_ndx(desde):
    txt = curl("https://fred.stlouisfed.org/graph/fredgraph.csv?id=NASDAQ100&cosd=" + desde)
    out = []
    for l in txt.strip().splitlines()[1:]:
        d, _, v = l.partition(",")
        try:
            if float(v) > 0:
                out.append((d, float(v)))
        except ValueError:
            pass
    return out

def fusionar(viejo, nuevo):
    """viejo: lista [(fecha, cierre)] ordenada. nuevo: idem. Devuelve (lista, añadidos)."""
    dv = dict(viejo)
    ratio = 1.0
    for d, c in reversed(nuevo):
        if d in dv:
            ratio = dv[d] / c
            break
    if not (0.5 < ratio < 2):
        ratio = 1.0
    añadidos = 0
    for d, c in nuevo:
        if d not in dv:
            dv[d] = c * ratio
            añadidos += 1
    return sorted(dv.items()), añadidos

def main():
    meta = {"actualizado": datetime.datetime.now(datetime.timezone.utc).isoformat(timespec="seconds"), "activos": {}}
    for k, sym in ACTIVOS.items():
        ruta = os.path.join(RAIZ, "data", k + ".csv")
        viejo = [(r[0], float(r[1])) for r in list(csv.reader(open(ruta)))[1:]]
        desde = (datetime.date.fromisoformat(viejo[-1][0]) - datetime.timedelta(days=20)).isoformat()
        p1 = int(datetime.datetime.fromisoformat(desde).replace(tzinfo=datetime.timezone.utc).timestamp())
        nuevo, fuente = [], None
        try:
            nuevo = yahoo(sym, p1); fuente = "yahoo"
        except Exception as e:
            print(k, "Yahoo falló:", e, file=sys.stderr)
        if not nuevo and k == "NDX":
            nuevo = fred_ndx(desde); fuente = "fred" if nuevo else None
        añadidos = 0
        if nuevo:
            todo, añadidos = fusionar(viejo, nuevo)
            if añadidos:
                with open(ruta, "w") as f:
                    f.write("date,close\n" + "\n".join("%s,%s" % (d, round(c, 4)) for d, c in todo) + "\n")
                viejo = todo
        meta["activos"][k] = {"simbolo": sym, "ultimo": viejo[-1][0], "filas": len(viejo), "añadidos": añadidos, "fuente": fuente}
        print(k, viejo[-1][0], "+%d" % añadidos, fuente)
        time.sleep(2)
    with open(os.path.join(RAIZ, "data", "meta.json"), "w") as f:
        json.dump(meta, f, ensure_ascii=False, indent=1)

if __name__ == "__main__":
    main()
