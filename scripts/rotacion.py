#!/usr/bin/env python3
"""Añade los días nuevos a data/rotacion/historico.csv, que lee la página «Rotación Nasdaq con fondos».

Series (índices de rentabilidad total en euros, brutos: las comisiones las aplica la página):
  NDX    fondo indexado al Nasdaq-100 sin cubrir divisa: QQQ ajustado por dividendos (Yahoo), se le devuelve
         su comisión del 0,20 % y se pasa a euros con el cambio de referencia diario del BCE.
  EGB    fondo de bonos de gobierno de la zona euro: cartera sintética de bonos a la par (2 a 25 años) valorada
         con la curva cupón cero de todos los emisores de la zona euro del BCE.
  MM     fondo monetario: €STR del BCE, base ACT/360.
  GOLD   oro en euros (futuro continuo GC=F de Yahoo / cambio del BCE). Solo es invertible con ETC.
  WORLD  fondo indexado MSCI World: índice de precio en dólares (Yahoo) + 1,9 % anual de dividendos netos
         estimados, en euros (cambio del BCE).
Uso: python3 scripts/rotacion.py
Solo añade un día cuando todas las fuentes tienen dato de ese día o posterior (los festivos repiten el último).
Si una fuente no responde, avisa y no toca el histórico: la ejecución siguiente añade los días que falten. Solo
termina con error cuando faltan MAX_ATRASO días hábiles o más.
El histórico anterior a esta versión se construyó con scripts/rotacion_historico.py.
"""
import csv, datetime as dt, json, math, os, subprocess, time, urllib.parse

RAIZ = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
FICH = os.path.join(RAIZ, 'data', 'rotacion', 'historico.csv')
META = os.path.join(RAIZ, 'data', 'rotacion', 'meta.json')
NODES = [1, 2, 3, 5, 7, 10, 15, 20, 25, 30]
EGB_M = [2, 4, 6, 8.5, 12.5, 17.5, 25]
EGB_W = [0.22, 0.19, 0.14, 0.17, 0.09, 0.07, 0.12]
UA = 'Mozilla/5.0'
MAX_ATRASO = 2
LIMITE = time.time() + 12 * 60  # hora tope de las descargas; el trabajo de GitHub se corta a los 30 minutos


class SinDatos(Exception):
    """una fuente externa no responde o no trae datos"""


def curl(url, esperas=(15, 60, 120, 0)):
    motivo = 'se acabó el tiempo'
    for espera in esperas:
        queda = LIMITE - time.time()
        if queda < 15:
            break
        r = subprocess.run(['curl', '-sS', '--fail', '-m', str(int(min(150, queda))), '-A', UA, url],
                           capture_output=True, text=True)
        if r.returncode == 0 and r.stdout.strip():
            return r.stdout
        motivo = r.stderr.strip() or 'respuesta vacía'
        time.sleep(max(0, min(espera, LIMITE - time.time())))
    raise SinDatos('%s no responde (%s)' % (urllib.parse.urlsplit(url).hostname, motivo))


def yahoo(sym, desde):
    p1 = int(time.mktime(desde.timetuple()))
    u = ('https://query1.finance.yahoo.com/v8/finance/chart/%s?period1=%d&period2=%d&interval=1d&events=div%%2Csplit'
         % (urllib.parse.quote(sym, safe=''), p1, int(time.time()) + 86400))
    try:
        j = json.loads(curl(u))['chart']['result'][0]
        m, ts = j['meta'], j.get('timestamp') or []
        q = j['indicators']['quote'][0]['close']
    except (ValueError, KeyError, TypeError, IndexError):
        raise SinDatos('Yahoo no trae datos de ' + sym)
    adj = (j['indicators'].get('adjclose') or [{}])[0].get('adjclose')
    off = m.get('gmtoffset', 0)
    out = {}
    for i, t in enumerate(ts):
        c = adj[i] if adj and adj[i] is not None else q[i]
        if c and c > 0:
            out[dt.datetime.fromtimestamp(t + off, dt.timezone.utc).date()] = c
    # descarta la barra del día en curso si su mercado sigue abierto
    cp = (m.get('currentTradingPeriod') or {}).get('regular')
    if cp and cp['start'] <= time.time() < cp['end'] and out:
        out.pop(max(out))
    return out


def ecb(flujo, clave, desde):
    """{clave de la serie: {fecha: valor}}. Con «+» en la clave se piden varias series en una sola petición."""
    u = ('https://data-api.ecb.europa.eu/service/data/%s/%s?format=csvdata&detail=dataonly&startPeriod=%s'
         % (flujo, clave, desde.isoformat()))
    out = {}
    for r in csv.DictReader(curl(u).splitlines()):
        if r.get('OBS_VALUE') not in (None, '', 'NaN'):
            serie = out.setdefault(r['KEY'][len(flujo) + 1:], {})
            serie[dt.date.fromisoformat(r['TIME_PERIOD'])] = float(r['OBS_VALUE'])
    return out


def asof(serie, d):
    """último valor con fecha <= d"""
    ks = [k for k in serie if k <= d]
    return serie[max(ks)] if ks else None


def zr(curve, m):
    """tipo cupón cero (decimal) interpolado linealmente; plano fuera de [1, 30]"""
    if m <= NODES[0]:
        return curve[0] / 100
    if m >= NODES[-1]:
        return curve[-1] / 100
    for a in range(len(NODES) - 1):
        if NODES[a] <= m <= NODES[a + 1]:
            w = (m - NODES[a]) / (NODES[a + 1] - NODES[a])
            return (curve[a] * (1 - w) + curve[a + 1] * w) / 100


def egb_ret(c0, c1, dt_years):
    tot = 0.0
    for M, w in zip(EGB_M, EGB_W):
        ks = list(range(1, int(math.ceil(M)) + 1))
        ks = [float(k) for k in ks]
        ks[-1] = M
        df0 = [math.exp(-zr(c0, k) * k) for k in ks]
        c = (1 - df0[-1]) / sum(df0)
        k1 = [max(k - dt_years, 1e-6) for k in ks]
        p1 = sum(c * math.exp(-zr(c1, k) * k) for k in k1) + math.exp(-zr(c1, k1[-1]) * k1[-1])
        tot += w * (p1 - 1)
    return tot


def descargar(desde):
    fx, estr, curva = 'D.USD.EUR.SP00.A', 'B.EU000A2X2A25.WT', 'B.U2.EUR.4F.G_N_C.SV_C_YM.'
    src = {
        'QQQ': yahoo('QQQ', desde),
        'FX': ecb('EXR', fx, desde).get(fx),
        'GC': yahoo('GC=F', desde),
        'MX': yahoo('^990100-USD-STRD', desde),
        'NDXP': yahoo('^NDX', desde),
        'ESTR': ecb('EST', estr, desde).get(estr),
    }
    yc = ecb('YC', curva + '+'.join('SR_%dY' % m for m in NODES), desde)
    for m in NODES:
        src['Y%d' % m] = yc.get(curva + 'SR_%dY' % m)
    vacias = [k for k, s in src.items() if not s]
    if vacias:
        raise SinDatos('sin datos de ' + ', '.join(vacias))
    return src


def ampliar(filas, src):
    """añade al histórico los días que ya tienen todas las fuentes y devuelve la fecha del último"""
    cols = list(filas[0].keys())
    ultimo = dt.date.fromisoformat(filas[-1]['date'])
    fin = min(max(s) for s in src.values())
    prev = {c: float(filas[-1][c]) for c in cols if c != 'date'}
    d0 = ultimo
    nuevas = []
    d = ultimo + dt.timedelta(days=1)
    while d <= fin:
        if d.weekday() < 5:
            dias = (d - d0).days
            fx0, fx1 = asof(src['FX'], d0), asof(src['FX'], d)
            q0, q1 = asof(src['QQQ'], d0), asof(src['QQQ'], d)
            g0, g1 = asof(src['GC'], d0), asof(src['GC'], d)
            x0, x1 = asof(src['MX'], d0), asof(src['MX'], d)
            r0 = asof(src['ESTR'], d0)
            c0 = [asof(src['Y%d' % m], d0) for m in NODES]
            c1 = [asof(src['Y%d' % m], d) for m in NODES]
            if None in (fx0, fx1, q0, q1, g0, g1, x0, x1, r0) or None in c0 or None in c1:
                raise SystemExit('faltan datos alrededor de %s' % d)
            t = dias / 365.25
            row = dict(prev)
            row['NDX'] = prev['NDX'] * (q1 / q0) * math.exp(0.0020 * t) * (fx0 / fx1)
            row['WORLD'] = prev['WORLD'] * (x1 / x0) * math.exp(0.019 * t) * (fx0 / fx1)
            row['GOLD'] = prev['GOLD'] * (g1 / g0) * (fx0 / fx1)
            row['EGB'] = prev['EGB'] * (1 + egb_ret(c0, c1, t))
            row['MM'] = prev['MM'] * (1 + r0 / 100 * dias / 360)
            row['EURUSD'] = fx1
            row['NDX_USD'] = asof(src['NDXP'], d)  # índice de precio, solo informativo
            nuevas.append((d, row))
            prev, d0 = row, d
        d += dt.timedelta(days=1)
    if nuevas:
        with open(FICH, 'a', newline='') as f:
            w = csv.writer(f)
            for d, row in nuevas:
                w.writerow([d.isoformat()] + ['%.8g' % row[c] for c in cols if c != 'date'])
    meta = {'actualizado': dt.datetime.now(dt.timezone.utc).isoformat(timespec='seconds'),
            'ultimo': (nuevas[-1][0] if nuevas else ultimo).isoformat(), 'añadidos': len(nuevas),
            'fuentes_hasta': {k: max(s).isoformat() for k, s in src.items()}}
    json.dump(meta, open(META, 'w'), ensure_ascii=False, indent=1)
    print('rotación: %d días añadidos, último %s' % (len(nuevas), meta['ultimo']))
    return nuevas[-1][0] if nuevas else ultimo


def pascua(y):
    a, b, c = y % 19, y // 100, y % 100
    h = (19 * a + b - b // 4 - (b - (b + 8) // 25 + 1) // 3 + 15) % 30
    k = (32 + 2 * (b % 4) + 2 * (c // 4) - h - c % 4) % 7
    m = (a + 11 * h + 22 * k) // 451
    mes, dia = divmod(h + k - 7 * m + 114, 31)
    return dt.date(y, mes, dia + 1)


def habil(d):
    """día hábil del BCE (calendario TARGET)"""
    p = pascua(d.year)
    return (d.weekday() < 5 and d not in (p - dt.timedelta(days=2), p + dt.timedelta(days=1))
            and (d.month, d.day) not in ((1, 1), (5, 1), (12, 25), (12, 26)))


def atraso(ultimo, hoy):
    """días hábiles sin dato entre el último y hoy, sin contar hoy; lo normal es 0 o 1"""
    return sum(habil(ultimo + dt.timedelta(days=k)) for k in range(1, (hoy - ultimo).days))


def main():
    filas = list(csv.DictReader(open(FICH)))
    ultimo = dt.date.fromisoformat(filas[-1]['date'])
    try:
        ultimo = ampliar(filas, descargar(ultimo - dt.timedelta(days=45)))
    except SinDatos as e:
        print('::warning title=Rotación sin días nuevos::%s. La próxima ejecución añadirá los que falten.' % e)
    faltan = atraso(ultimo, dt.datetime.now(dt.timezone.utc).date())
    if faltan >= MAX_ATRASO:
        print('::error title=Datos de la rotación atrasados::El último dato es del %s y faltan %d días hábiles.'
              % (ultimo.strftime('%d/%m/%Y'), faltan))
        raise SystemExit(1)


if __name__ == '__main__':
    main()
