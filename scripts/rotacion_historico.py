# Script de referencia: construyó UNA VEZ el histórico de data/rotacion/historico.csv (18/12/2026).
# No lo ejecuta la automatización; los días nuevos los añade scripts/rotacion.py.
# Leía ficheros descargados a mano en /tmp/raw (y /tmp/funds solo para validar con fondos reales):
#   BCE (data-api.ecb.europa.eu): EXR/D.USD.EUR.SP00.A (ecb_usd.csv), EON/D.EONIA_TO.RATE (eonia.csv),
#       EST/B.EU000A2X2A25.WT (estr.csv), YC/B.U2.EUR.4F.G_N_C.SV_C_YM.SR_<n>Y (yc_all_<n>Y.csv).
#   Bundesbank: rendimientos cupón cero diarios de la deuda federal alemana, 1 a 30 años (bb_<nn>.csv).
#   FRED: EXGEUS (marcos por dólar), IRSTCI01DEM156N (tipo a un día alemán) y otras series auxiliares.
#   Yahoo Finance: QQQ, GC=F, ^990100-USD-STRD; datahub.io: oro mensual (gold_monthly.csv).
#   Repositorio: data/NDX.csv y data/MXWO.csv.
"""Construye series diarias en euros (rentabilidad total bruta, sin comisiones) para el backtest.

Salida: /home/user/work/series/series.csv con columnas
 date, EURUSD, NDX_USD (precio), NDX (fondo Nasdaq-100 en EUR, RT bruta), WORLD, GOLD, EGB, LONG, MM
y /home/user/work/series/navs.csv con los valores liquidativos reales de los fondos (para validar).
Las comisiones se aplican después, en el motor del backtest.
"""
import csv, math, os, sys
import numpy as np
import pandas as pd

RAW = '/tmp/raw'
FUNDS = '/tmp/funds'
REPO = '/home/user/datos-mercado/data'
OUT = '/home/user/work/series'
END = '2026-12-17'

def simple(fn):
    s = pd.read_csv(fn, parse_dates=['date']).set_index('date')['close']
    return s[~s.index.duplicated()].sort_index()

def fred(fn):
    df = pd.read_csv(fn)
    df.columns = ['date', 'v']
    df['v'] = pd.to_numeric(df['v'], errors='coerce')
    df['date'] = pd.to_datetime(df['date'])
    return df.dropna().set_index('date')['v']

def ecb(fn):
    rows = list(csv.DictReader(open(fn)))
    s = pd.Series({pd.Timestamp(r['TIME_PERIOD']): float(r['OBS_VALUE']) for r in rows if r['OBS_VALUE'] not in ('', 'NaN')})
    return s.sort_index()

def bbk(fn):
    out = {}
    for line in open(fn, encoding='utf-8-sig'):
        p = line.strip().split(',')
        if len(p) >= 2 and len(p[0]) == 10 and p[0][:2] in ('19', '20') and p[1] not in ('.', ''):
            out[pd.Timestamp(p[0])] = float(p[1])
    return pd.Series(out).sort_index()

cal = pd.bdate_range('1986-01-02', END)

def on_cal(s, interp=False):
    s = s[~s.index.duplicated()].sort_index()
    if interp:
        u = s.index.union(cal)
        s = np.exp(np.log(s.reindex(u)).interpolate(method='time'))
    return s.reindex(s.index.union(cal)).ffill().reindex(cal)

# ---------- tipo de cambio (USD por EUR) ----------
# Desde 1999: cambio de referencia diario del BCE (14:15 CET). Es oficial, se publica cada día y, en las pruebas
# con los valores liquidativos reales, sigue a los fondos tan bien como el dato de mediodía de la Reserva Federal.
# Antes de 1999: marco alemán (mensual, Reserva Federal) / 1,95583, interpolado; solo sirve para calentar señales.
fx_ecb = ecb(f'{RAW}/ecb_usd.csv')
dem = fred(f'{RAW}/EXGEUS.csv')  # DEM por USD, mensual (medias)
fx_pre = 1.95583 / dem
fx_pre.index = fx_pre.index + pd.Timedelta(days=14)  # media mensual -> mitad de mes
fx = pd.concat([fx_pre[fx_pre.index < '1999-01-04'], fx_ecb])
fx = on_cal(fx[~fx.index.duplicated(keep='first')], interp=True)
fx_d = on_cal(fx_ecb)
fx[fx.index >= '1999-01-04'] = fx_d[fx_d.index >= '1999-01-04']
fx_level = fx

# ---------- Nasdaq-100 ----------
ndx = simple(f'{REPO}/NDX.csv')
qqq = simple(f'{FUNDS}/QQQ.csv')
ndx_c = on_cal(ndx)
t = (cal - cal[0]).days / 365.25
tr_pre = ndx_c * np.exp(0.005 * t)  # dividendos estimados 0,5 %/año antes de QQQ (solo afecta a 1986-03/1999)
qqq_c = on_cal(qqq)
qqq_gross = qqq_c * np.exp(0.0020 * t)  # QQQ ya descuenta su comisión (0,20 %): se le devuelve
start_q = pd.Timestamp('1999-03-10')
r_pre = tr_pre.pct_change()
r_q = qqq_gross.pct_change()
r = r_pre.where(cal <= start_q, r_q)
ndx_tr_usd = (1 + r.fillna(0)).cumprod()
ndx_eur = ndx_tr_usd / fx
ndx_eur = ndx_eur / ndx_eur.iloc[0] * 100

# ---------- MSCI World (precio USD + dividendos netos estimados 1,9 %/año) ----------
mx = on_cal(simple(f'{REPO}/MXWO.csv'))
world = mx * np.exp(0.019 * t) / fx
world = world / world.iloc[0] * 100

# ---------- Oro (USD/onza) ----------
gm = pd.read_csv(f'{RAW}/gold_monthly.csv')
gm['Date'] = pd.to_datetime(gm['Date'] + '-15')
gm = gm.set_index('Date')['Price']
gc = simple(f'{FUNDS}/GC_F.csv')
gold_usd = pd.concat([gm[(gm.index >= '1985-06-01') & (gm.index < gc.index[0])], gc])
gold_usd = on_cal(gold_usd[~gold_usd.index.duplicated()], interp=True)
gold_usd[gold_usd.index >= gc.index[0]] = on_cal(gc)[gold_usd.index >= gc.index[0]]
gold = gold_usd / fx
gold = gold / gold.iloc[0] * 100

# ---------- Monetario: EONIA (1999-2019) + €STR; antes, interbancario a un día de Alemania (mensual) ----------
eonia = ecb(f'{RAW}/eonia.csv')
estr = ecb(f'{RAW}/estr.csv')
call_de = fred(f'{RAW}/IRSTCI01DEM156N.csv')
call_de.index = call_de.index + pd.Timedelta(days=14)
rate = pd.concat([call_de[call_de.index < '1999-01-04'], eonia[eonia.index < '2019-10-01'], estr[estr.index >= '2019-10-01']])
rate = rate[~rate.index.duplicated()].sort_index()
rate_c = rate.reindex(rate.index.union(cal)).interpolate(method='time').ffill().reindex(cal)
days = pd.Series(cal, index=cal).diff().dt.days.fillna(0)
mm = (1 + rate_c.shift(1).fillna(rate_c.iloc[0]) / 100 * days / 360).cumprod() * 100

# ---------- Curva cupón cero: Bundesbank (Alemania, 1997-2004) + BCE (todos los emisores de la zona euro, 2004-) ----------
nodes = [1, 2, 3, 5, 7, 10, 15, 20, 25, 30]
bb = {m: bbk(f'{RAW}/bb_{m:02d}.csv') for m in nodes}
ec = {m: ecb(f'{RAW}/yc_all_{m}Y.csv') for m in nodes}
switch = pd.Timestamp('2004-09-06')
curve = {}
for m in nodes:
    b = bb[m]
    if m in (25, 30):
        b = b.combine_first(bb[20])  # 25 y 30 años no existen antes de 2000-08: plano desde 20 años
    s = pd.concat([b[b.index < switch], ec[m][ec[m].index >= switch]])
    curve[m] = s
C = pd.DataFrame(curve).sort_index()
C = C.reindex(C.index.union(cal)).ffill().reindex(cal)  # % continuo
valid = C.notna().all(axis=1)

def zr(row, mats):
    """tipo cupón cero (decimal) interpolado linealmente; plano fuera de [1,30]"""
    return np.interp(mats, nodes, row / 100.0)

def par_bond_index(maturities, weights):
    idx = np.full(len(cal), np.nan)
    Cv = C.values
    level = None
    for i in range(1, len(cal)):
        if not (valid.iloc[i] and valid.iloc[i - 1]):
            continue
        if level is None:
            level = 100.0
            idx[i - 1] = level
        dt = (cal[i] - cal[i - 1]).days / 365.25
        tot = 0.0
        for M, w in zip(maturities, weights):
            k = np.arange(1, int(math.ceil(M)) + 1, dtype=float)
            k[-1] = M
            z0 = zr(Cv[i - 1], k)
            df0 = np.exp(-z0 * k)
            c = (1 - df0[-1]) / df0.sum()  # cupón par (anual)
            k1 = np.maximum(k - dt, 1e-6)
            z1 = zr(Cv[i], k1)
            p1 = (c * np.exp(-z1 * k1)).sum() + np.exp(-z1[-1] * k1[-1])
            tot += w * (p1 - 1)  # precio sucio: ya incluye el cupón devengado
        level *= 1 + tot
        idx[i] = level
    return pd.Series(idx, index=cal)

EGB_M = [2, 4, 6, 8.5, 12.5, 17.5, 25]
EGB_W = [0.22, 0.19, 0.14, 0.17, 0.09, 0.07, 0.12]
LONG_M = [22, 26, 30]
LONG_W = [1 / 3, 1 / 3, 1 / 3]
egb = par_bond_index(EGB_M, EGB_W)
lng = par_bond_index(LONG_M, LONG_W)

df = pd.DataFrame({'EURUSD': fx_level, 'NDX_USD': ndx_c, 'NDX': ndx_eur, 'WORLD': world, 'GOLD': gold,
                   'EGB': egb, 'LONG': lng, 'MM': mm, 'RATE': rate_c})
df.index.name = 'date'
os.makedirs(OUT, exist_ok=True)
df.to_csv(f'{OUT}/series.csv', float_format='%.6f')

navs = {}
for k, fn in {'MYI_NDX': '0P0001MRGW.F', 'ING_NDX': '0P0001TF95.F', 'VAN_EGB': '0P00000RQE.F', 'VAN_20': '0P0000CV2T.F',
              'VAN_GBH': '0P00012I69.F', 'VAN_WORLD': '0P00000WLG.F', 'FID_WORLD': '0P0001CLDK.F', 'ING_MM': '0P0001R38U.F',
              'SCH_MM': '0P00000N5U.F'}.items():
    navs[k] = simple(f'{FUNDS}/{fn}.csv')
N = pd.DataFrame(navs)
N.index.name = 'date'
N.to_csv(f'{OUT}/navs.csv', float_format='%.6f')
print(df.dropna().iloc[[0, -1]])
print(df.notna().idxmax())
