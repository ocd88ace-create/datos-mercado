#!/usr/bin/env python3
"""Actualiza data/materias/historico.csv, que lee la página «Materias primas: arranque A-B-C».

Una columna por producto (ETC o ETF real, sin apalancar) con su precio de cierre en euros por título, sin
cubrir el dólar: el coste de rolar los futuros y la comisión del producto ya están dentro del precio.
Fuente: Yahoo Finance, bolsas de Londres (dólares, pasados a euros con el cambio de referencia del BCE) y
Milán o París (euros). Con dos bolsas se usa la media; si se separan más de un 5 %, la que encaja con los
días de alrededor. Además:
  EGB, MM  bonos de gobierno euro (solo para comparar con la regla anterior) y monetario (donde espera el
           dinero), copiados de data/rotacion/historico.csv
  EURUSD   cambio de referencia del BCE, de ese mismo archivo
Los días son los de data/rotacion/historico.csv: hay que ejecutar antes scripts/rotacion.py.

Uso: python3 scripts/materias.py          recalcula las últimas sesiones y añade las nuevas
     python3 scripts/materias.py --todo   reconstruye el histórico desde 2008
Recalcular las últimas sesiones corrige solo los cierres erróneos que Yahoo arregla días después. Si un
producto se queda sin precio, repite el último y lo anota en data/materias/meta.json; la página avisa.
"""
import csv, datetime as dt, json, math, os, statistics, subprocess, sys, time, urllib.parse
from concurrent.futures import ThreadPoolExecutor

RAIZ = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ROTA = os.path.join(RAIZ, 'data', 'rotacion', 'historico.csv')
FICH = os.path.join(RAIZ, 'data', 'materias', 'historico.csv')
META = os.path.join(RAIZ, 'data', 'materias', 'meta.json')
INICIO = dt.date(2008, 1, 2)
VENTANA = 15        # sesiones que se recalculan en cada actualización
CADUCA = 7          # días naturales sin cotizar a partir de los que un precio se considera parado
LIMITE = time.time() + 6 * 60
# Cierres de Milán que Yahoo da mal: el 16 y el 17 de julio de 2012 repiten un precio de junio, y en 2008 y hasta
# agosto de 2012 llegan con un día de retraso. Los retrasados solo se descartan si está Londres, que lleva el día bueno.
MILAN_MAL = [(dt.date(2012, 7, 16), dt.date(2012, 7, 17))]
MILAN_TARDE = [(dt.date(2008, 1, 1), dt.date(2009, 1, 1)), (dt.date(2012, 7, 18), dt.date(2012, 8, 10))]

# Bolsas de cada producto. Solo Milán o solo Londres donde la otra no tiene histórico fiable en Yahoo.
LM = lambda t: [(t + '.L', 'USD'), (t + '.MI', 'EUR')]
SERIES = {
    'PHAU': LM('PHAU'), 'PHAG': LM('PHAG'), 'PHPT': [('PHPT.MI', 'EUR')], 'PHPD': [('PHPD.MI', 'EUR')], 'PHPM': LM('PHPM'),
    'COPA': LM('COPA'), 'ALUM': LM('ALUM'), 'NICK': LM('NICK'), 'ZINC': LM('ZINC'), 'TINM': [('TINM.L', 'USD')],
    'LEAD': [('LEED.L', 'USD')], 'AIGI': LM('AIGI'),
    'CRUD': LM('CRUD'), 'BRNT': LM('BRNT'), 'NGAS': LM('NGAS'), 'UGAS': LM('UGAS'), 'AIGE': [('AIGE.MI', 'EUR')],
    'CORN': LM('CORN'), 'WEAT': LM('WEAT'), 'SOYB': [('SOYB.MI', 'EUR')], 'COFF': [('COFF.MI', 'EUR')],
    'COCO': [('COCO.L', 'USD')], 'SUGA': LM('SUGA'), 'COTN': LM('COTN'), 'AIGA': [('AIGA.MI', 'EUR')],
    'HOGS': LM('HOGS'), 'CATL': [('CATL.L', 'USD')],
    'AIGC': LM('AIGC'), 'COMF': [('COMF.L', 'USD')], 'COMO': [('COMO.PA', 'EUR')],
}


def yahoo(sym, divisa, desde):
    """{fecha: cierre}, ajustado por contrasplits; vacío si no responde o cotiza en otra divisa"""
    u = ('https://query1.finance.yahoo.com/v8/finance/chart/%s?period1=%d&period2=%d&interval=1d&events=div%%2Csplit'
         % (urllib.parse.quote(sym, safe=''), int(time.mktime(desde.timetuple())), int(time.time()) + 86400))
    for espera in (3, 15, 40, 0):
        if time.time() > LIMITE:
            break
        r = subprocess.run(['curl', '-sS', '-m', '40', '-A', 'Mozilla/5.0', u], capture_output=True, text=True)
        try:
            j = json.loads(r.stdout)['chart']
            if j.get('error') and j['error'].get('code') == 'Not Found':
                break
            j = j['result'][0]
            if j['meta'].get('currency') != divisa:
                print('%s cotiza en %s y no en %s: no se usa' % (sym, j['meta'].get('currency'), divisa))
                break
            q = j['indicators']['quote'][0]['close']
            adj = (j['indicators'].get('adjclose') or [{}])[0].get('adjclose') or q
            off = j['meta'].get('gmtoffset', 0)
            return {dt.datetime.fromtimestamp(t + off, dt.timezone.utc).date(): c
                    for t, c in zip(j['timestamp'], adj) if c and c > 0}
        except (ValueError, KeyError, TypeError, IndexError):
            time.sleep(max(0, min(espera, LIMITE - time.time())))
    return {}


def asof(serie, dias):
    """valor vigente cada día (el del propio día o el último anterior, si no es de hace más de CADUCA días)"""
    out, ks, k, u = {}, sorted(serie), 0, None
    for d in dias:
        while k < len(ks) and ks[k] <= d:
            u = ks[k]
            k += 1
        if u is not None and (d - u).days <= CADUCA:
            out[d] = serie[u]
    return out


def reescala(x, otra):
    """contrasplits que Yahoo no ajustó: un salto de más de 8 veces se quita de los días anteriores"""
    ds = sorted(x)
    for a, b in zip(ds, ds[1:]):
        salto = x[b] - x[a]
        if abs(salto) > math.log(8):
            real = otra[b] - otra[a] if otra and a in otra and b in otra else 0.0
            if abs(real) > .5:
                real = 0.0
            for d in ds:
                if d < b:
                    x[d] += salto - real


def sin_picos(x, umbral=.12):
    """quita los cierres sueltos que saltan más de un 12 % y vuelven en tres días o menos"""
    for k in (1, 2, 3):
        ds = sorted(x)
        v = [x[d] for d in ds]
        malos = set()
        for i in range(1, len(v) - k):
            ida, vuelta = v[i] - v[i - 1], v[i + k] - v[i + k - 1]
            if abs(ida) > umbral and ida * vuelta < 0 and abs(v[i + k] - v[i - 1]) < abs(ida) * .35:
                malos.update(range(i, i + k))
        for i in malos:
            x.pop(ds[i], None)


def combina(bolsas, dias):
    """logaritmo del precio en euros de cada día a partir de una o dos bolsas"""
    for i, x in enumerate(bolsas):
        reescala(x, bolsas[1 - i] if len(bolsas) == 2 else None)
    for x in bolsas:
        sin_picos(x)
    if len(bolsas) == 1:
        return bolsas[0]
    a, b = bolsas
    media = {d: (a[d] + b[d]) / 2 for d in dias if d in a and d in b}
    out = {}
    for i, d in enumerate(dias):
        if d in media:
            out[d] = media[d]
            if abs(a[d] - b[d]) > .05:
                cerca = [media[q] for q in dias[max(0, i - 3):i + 4] if q in media]
                m = statistics.median(cerca)
                out[d] = a[d] if abs(a[d] - m) < abs(b[d] - m) else b[d]
        elif d in a or d in b:
            out[d] = a.get(d, b.get(d))
    return out


def precios(t, dias, fx, desde):
    """{día: logaritmo del precio en euros} de los días con cotización y fecha de la última"""
    bolsas = []
    dentro = lambda d, tramos: any(a <= d <= b for a, b in tramos)
    for sym, divisa in SERIES[t]:
        s = yahoo(sym, divisa, desde)
        if sym.endswith('.MI'):
            s = {d: c for d, c in s.items() if not dentro(d, MILAN_MAL)
                 and not (dentro(d, MILAN_TARDE) and any(d in b for b in bolsas))}
        ds = sorted(s)
        # un cierre idéntico al anterior suele ser un día sin operaciones: cuenta como día sin precio
        x = {d: math.log(s[d] / (fx[d] if divisa == 'USD' else 1))
             for i, d in enumerate(ds) if d in fx and not (i and s[d] == s[ds[i - 1]])}
        if x:
            bolsas.append(x)
    return combina(bolsas, dias) if bolsas else {}


def main():
    todo = '--todo' in sys.argv
    rota = [r for r in csv.DictReader(open(ROTA)) if r['date'] >= INICIO.isoformat()]
    dias = [dt.date.fromisoformat(r['date']) for r in rota]
    fx = {d: float(r['EURUSD']) for d, r in zip(dias, rota)}
    filas = [] if todo else list(csv.DictReader(open(FICH)))
    viejo = {dt.date.fromisoformat(r['date']): r for r in filas}
    if filas:   # se conserva todo hasta el ancla y se recalcula desde ella
        ancla = sorted(viejo)[-min(VENTANA, len(viejo))]
        nuevos = [d for d in dias if d > ancla]
        desde = ancla - dt.timedelta(days=20)
    else:
        ancla, nuevos, desde = None, dias, INICIO - dt.timedelta(days=5)
    ultimo_viejo = max(viejo) if viejo else None
    with ThreadPoolExecutor(4) as ex:
        px = dict(zip(SERIES, ex.map(lambda t: precios(t, [d for d in dias if d >= desde], fx, desde), SERIES)))
    vacias = [t for t in SERIES if not px[t]]
    if todo and vacias:
        raise SystemExit('Reconstrucción cancelada, no se toca el histórico: sin datos de ' + ', '.join(vacias))
    if len(vacias) > len(SERIES) / 3:
        print('::warning title=Materias primas sin días nuevos::Yahoo no responde para %d productos. '
              'La próxima ejecución añadirá los días que falten.' % len(vacias))
        return
    col, info = {}, {}
    for t in SERIES:
        x = px[t]
        vig = asof(x, sorted(set(dias) | set(x)))
        if ancla:   # empalma con lo publicado: mantiene la escala aunque haya habido un contrasplit
            p0 = float(viejo[ancla][t]) if viejo[ancla].get(t) else None
            k = math.log(p0) - vig[ancla] if p0 and ancla in vig else 0.0
            if abs(k) < 2e-5:   # solo es el redondeo del archivo
                k = 0.0
            prev = p0
        else:
            k, prev = 0.0, None
        out = {}
        for d in nuevos:
            if d in vig:
                prev = math.exp(vig[d] + k)
            elif d in viejo and viejo[d].get(t):
                prev = float(viejo[d][t])
            out[d] = prev
        col[t] = out
        if x:
            u = max(d for d in x if d <= dias[-1]) if any(d <= dias[-1] for d in x) else max(x)
            info[t] = {'precio': float('%.6g' % math.exp(x[u])), 'fecha': u.isoformat()}
        else:   # sin respuesta: se conserva lo que se sabía
            try:
                info[t] = json.load(open(META))['productos'][t]
            except (OSError, KeyError, ValueError):
                info[t] = {}
    os.makedirs(os.path.dirname(FICH), exist_ok=True)
    cab = ['date'] + list(SERIES) + ['EGB', 'MM', 'EURUSD']
    ref = {d: r for d, r in zip(dias, rota)}
    with open(FICH + '.tmp', 'w', newline='') as f:
        w = csv.writer(f, lineterminator='\n')
        w.writerow(cab)
        for d in sorted(viejo):
            if d <= ancla:
                w.writerow([viejo[d].get(c, '') for c in cab])
        for d in nuevos:
            w.writerow([d.isoformat()] + ['%.6g' % col[t][d] if col[t][d] else '' for t in SERIES]
                       + ['%.7g' % float(ref[d][c]) for c in ('EGB', 'MM', 'EURUSD')])
    os.replace(FICH + '.tmp', FICH)
    paradas = [t for t in SERIES if not info[t] or (dias[-1] - dt.date.fromisoformat(info[t]['fecha'])).days > CADUCA]
    meta = {'actualizado': dt.datetime.now(dt.timezone.utc).isoformat(timespec='seconds'), 'ultimo': dias[-1].isoformat(),
            'añadidos': len([d for d in nuevos if not ultimo_viejo or d > ultimo_viejo]), 'productos': info}
    json.dump(meta, open(META, 'w'), ensure_ascii=False, indent=1)
    print('materias primas: %d días añadidos, último %s' % (meta['añadidos'], meta['ultimo']))
    if paradas:
        print('::warning title=Materias primas con precio parado::Sin cotización reciente en Yahoo: %s.' % ', '.join(paradas))


if __name__ == '__main__':
    main()
