#!/usr/bin/env node
// Alertas de la página «Rotación Nasdaq con fondos».
// Calcula la señal con el mismo motor de la página (lo lee de rotacion/index.html) y, si la última
// revisión pide mover dinero, abre una incidencia en GitHub asignada al dueño del repositorio, que
// GitHub envía por correo. Si se pide, también recuerda la aportación el último día hábil de cada mes.
// Los ajustes están en config/alertas-rotacion.json. No usa ni publica importes: el repositorio es público.
//
// Variables de entorno:
//   GITHUB_TOKEN, GITHUB_REPOSITORY  las pone GitHub Actions.
//   PRUEBA=1   crea una incidencia de prueba que dice qué tocaría hacer si hoy fuera el día.
//   SECO=1     no llama a GitHub: escribe en pantalla lo que haría.
//   HASTA=AAAA-MM-DD  usa los datos solo hasta esa fecha (para probar revisiones pasadas).
//   HOY=AAAA-MM-DD    fecha de hoy (por defecto, la del sistema; con HASTA, el día hábil siguiente).
//   CONFIG=ruta       otro archivo de ajustes (para probar).
'use strict';
const fs = require('fs');
const path = require('path');

const ROOT = path.join(__dirname, '..');
const PAGINA = 'https://ocd88ace-create.github.io/datos-mercado/rotacion/';
const ETIQUETA = 'alerta-rotacion';

// ---------- motor de la página ----------
const html = fs.readFileSync(path.join(ROOT, 'rotacion/index.html'), 'utf8');
const motor = html.split('/*ENGINE START*/')[1].split('/*ENGINE END*/')[0];
const E = new Function(motor + ';return {parseCSV,netReturns,makeRule,run,ASSETS,isDec,isBD};')();
const { ASSETS, isBD } = E;

// ---------- ajustes ----------
// Valores de reserva: los mismos que config/alertas-rotacion.json, por si falta el archivo o algún ajuste.
const DEF = {
  activas: true, regla: 'mom', refugio: 'TREND', revision: 'm', meses: 8, volatilidad_objetivo: 20,
  ventana_volatilidad: 63, meses_refugio: 0, umbral: 5, sesiones_traspaso: 3, gastos_nasdaq: 1.4, inicio: '1999-01-04',
  aviso_aportacion: true, destino_aportacion: 'pesos',
};
let cfg = { ...DEF };
const fcfg = process.env.CONFIG || path.join(ROOT, 'config/alertas-rotacion.json');
if (fs.existsSync(fcfg)) cfg = { ...DEF, ...JSON.parse(fs.readFileSync(fcfg, 'utf8')) };
else console.log('::warning title=Faltan los ajustes de las alertas::No está ' + path.relative(ROOT, fcfg) + ': se usan los de reserva de scripts/alertas.js.');
const okv = (v, lista, d) => (lista.includes(v) ? v : d);
const RND = { TREND: 10, MM: 10, MOMG: 6, MOMW: 6 }; // meses del refugio si el archivo no los trae
const P = {
  rule: okv(cfg.regla, ['combo', 'mom', 'sma', 'vol', 'bh'], DEF.regla),
  ref: okv(cfg.refugio, ['TREND', 'MM', 'MOMG', 'MOMW'], 'TREND'),
  fq: okv(cfg.revision, ['m', 'w', 'ws'], 'm'),
  n: Math.round(Math.min(24, Math.max(2, +cfg.meses || DEF.meses))),
  vt: Math.min(60, Math.max(5, +cfg.volatilidad_objetivo || 20)) / 100,
  vn: Math.round(Math.min(252, Math.max(10, +cfg.ventana_volatilidad || 63))),
  th: Math.min(30, Math.max(0, +cfg.umbral || 0)) / 100,
  L: Math.round(Math.min(15, Math.max(0, +cfg.sesiones_traspaso || 0))),
  ter: Math.min(3, Math.max(0, +cfg.gastos_nasdaq || 0)) / 100,
  ini: cfg.inicio,
  ap: cfg.aviso_aportacion === true,
  apm: okv(cfg.destino_aportacion, ['pesos', 'ndxrot', 'ndx'], 'pesos'),
};

// ---------- textos (los mismos que la página) ----------
const pad = (x) => String(x).padStart(2, '0');
const nf = (x, d = 1) => (Math.abs(x) < 0.5 * 10 ** -d ? 0 : x).toLocaleString('es-ES', { minimumFractionDigits: d, maximumFractionDigits: d }).replace('-', '−');
const pc = (x, d = 1) => nf(x * 100, d) + ' %';
const fd = (ms) => { const d = new Date(ms); return pad(d.getUTCDate()) + '/' + pad(d.getUTCMonth() + 1) + '/' + d.getUTCFullYear(); };
const fdl = (ms) => new Date(ms).toLocaleDateString('es-ES', { weekday: 'long', day: 'numeric', month: 'long', year: 'numeric', timeZone: 'UTC' });
const NM = { NDX: 'Nasdaq-100', EGB: 'Bonos euro', MM: 'Monetario', GOLD: 'Oro (ETC)', WORLD: 'Bolsa mundial' };
const LO = { NDX: 'Nasdaq', EGB: 'bonos euro', MM: 'monetario', GOLD: 'oro', WORLD: 'bolsa mundial' };
const FNs = { NDX: 'fondo Nasdaq', EGB: 'fondo de bonos euro', MM: 'fondo monetario', GOLD: 'ETC de oro', WORLD: 'fondo de bolsa mundial' };
P.rn = Math.round(Math.min(24, Math.max(2, +cfg.meses_refugio || RND[P.ref])));
const ORDER = ['NDX', 'WORLD', 'GOLD', 'EGB', 'MM'];
const RN = { combo: 'Combinada', mom: 'Momentum', sma: 'Tendencia', vol: 'Solo volatilidad', bh: 'Mantener el Nasdaq' };
const RF = { TREND: 'bonos euro o monetario', MM: 'monetario', MOMG: 'el mejor de bonos, oro y monetario', MOMW: 'el mejor de bonos, oro, bolsa mundial y monetario' };
const FQT = { m: 'revisión mensual', w: 'revisión semanal', ws: 'revisión semanal solo para bajar el Nasdaq' };
const MES = ['enero', 'febrero', 'marzo', 'abril', 'mayo', 'junio', 'julio', 'agosto', 'septiembre', 'octubre', 'noviembre', 'diciembre'];
const wl = (w) => ORDER.filter((a) => (w[a] || 0) >= 0.005).map((a) => [a, w[a]]).sort((x, y) => y[1] - x[1]);
const joinY = (a) => (a.length < 2 ? a.join('') : a.slice(0, -1).join(', ') + ' y ' + a[a.length - 1]);
const wtext = (w) => joinY(wl(w).map(([a, v]) => pc(v, 0) + ' ' + LO[a]));
const clean = (w) => { const o = {}; for (const a in w) if (w[a] > 1e-9) o[a] = w[a]; return o; };
function pairUp(sells, buys) {
  const S2 = sells.map((x) => [x[0], x[1]]).sort((x, y) => y[1] - x[1]), B = buys.map((x) => [x[0], x[1]]).sort((x, y) => y[1] - x[1]), out = [];
  let i = 0, j = 0;
  while (i < S2.length && j < B.length) { const x = Math.min(S2[i][1], B[j][1]); if (x > 1e-6) out.push([S2[i][0], B[j][0], x]); S2[i][1] -= x; B[j][1] -= x; if (S2[i][1] <= 1e-9) i++; if (B[j][1] <= 1e-9) j++; }
  return out;
}
function plan(cur, tw, th) {
  let ch = 0; for (const a of ASSETS) ch += Math.abs((tw[a] || 0) - (cur[a] || 0)); ch /= 2; if (ch <= th) return { ch, pairs: [] };
  const sells = [], def = []; let tr = 0, sd = 0;
  for (const a of ASSETS) { const c = cur[a] || 0, t = tw[a] || 0; if (c > t + th) { sells.push([a, c - t]); tr += c - t; } const d = Math.max(0, t - c); if (d > 0) { def.push([a, d]); sd += d; } }
  const pairs = sd > 0 ? pairUp(sells, def.map(([a, d]) => [a, tr * d / sd])) : [];
  for (const p of pairs) p.push(!(tw[p[0]] > 0) && pairs.filter((q) => q[0] === p[0]).length === 1);
  return { ch, pairs };
}
const opLine = ([a, b, x, all]) => {
  const g = a === 'GOLD' || b === 'GOLD', to = g ? ' y compra el ' + FNs[b] : ' al ' + FNs[b];
  return (g ? 'Vende ' : 'Traspasa ') + (all ? 'todo el ' + FNs[a] + to + ' (hoy, el ' + pc(x, 0) + ' de la cartera)' : 'el ' + pc(x, 0) + ' de la cartera del ' + FNs[a] + to) + '.';
};
function dcaHow(w) {
  if (P.apm === 'pesos') { const l = wl(w); return l.length === 1 ? 'cómprala toda en el ' + FNs[l[0][0]] : 'repártela como la cartera de la estrategia: ' + wtext(w); }
  if (P.apm === 'ndxrot') return 'cómprala toda en el fondo Nasdaq; la revisión siguiente la repartirá si hace falta';
  return 'cómprala toda en el fondo Nasdaq y no la traspases nunca';
}

// ---------- calendario: días hábiles de la zona euro (isBD es el del motor de la página) ----------
const DAY = 864e5;
const nextBD = (ms) => { let x = ms + DAY; while (!isBD(x)) x += DAY; return x; };
const lastBDm = (ms) => { const d = new Date(ms); let e = Date.UTC(d.getUTCFullYear(), d.getUTCMonth() + 1, 0); while (!isBD(e)) e -= DAY; return e; };
const lastBDw = (ms) => { let e = ms + (5 - new Date(ms).getUTCDay()) * DAY; while (!isBD(e)) e -= DAY; return e; };
const isRev = (ms, fq) => isBD(ms) && (lastBDm(ms) === ms || (fq !== 'm' && lastBDw(ms) === ms));
const nextRev = (ms, fq) => { let x = ms + DAY; while (!isRev(x, fq)) x += DAY; return x; };
const firstBDm = (ms) => { const d = new Date(ms); let x = Date.UTC(d.getUTCFullYear(), d.getUTCMonth(), 1); while (!isBD(x)) x += DAY; return x; };
const toMs = (s) => Date.UTC(+s.slice(0, 4), +s.slice(5, 7) - 1, +s.slice(8, 10));

// ---------- señal ----------
const csvAll = fs.readFileSync(path.join(ROOT, 'data/rotacion/historico.csv'), 'utf8');
const corta = (txt, d) => txt.split(/\r?\n/).filter((l) => !/^\d{4}-/.test(l) || l.slice(0, 10) <= d).join('\n');
const csv = process.env.HASTA ? corta(csvAll, process.env.HASTA) : csvAll;
const fq = P.fq;
const rk = P.ref === 'MOMG' ? { ref: 'MOM', cands: ['EGB', 'GOLD', 'MM'], lb: P.rn } : P.ref === 'MOMW' ? { ref: 'MOM', cands: ['EGB', 'GOLD', 'WORLD', 'MM'], lb: P.rn } : { ref: P.ref, ref_n: P.rn };
// Estado de la estrategia con los datos de txt, como la pestaña Hoy de la página. Sin aportaciones:
// el aviso sigue la señal y no necesita importes.
function senal(txt) {
  const D = E.parseCSV(txt);
  const R = E.netReturns(D, { NDX: P.ter + 0.001, EGB: 0.0012, MM: 0.001, GOLD: 0.0012, WORLD: 0.001 });
  const f = P.rule === 'bh' ? E.makeRule(D, R, 'bh') : P.rule === 'combo' ? E.makeRule(D, R, 'combo', { n: P.n, vt: P.vt, vn: P.vn, ...rk }) : P.rule === 'mom' ? E.makeRule(D, R, 'trend', { kind: 'mom', n: P.n, ...rk }) : P.rule === 'sma' ? E.makeRule(D, R, 'trend', { n: P.n, ...rk }) : E.makeRule(D, R, 'vol', { vt: P.vt, vn: P.vn, ...rk });
  const full = E.run(D, R, f, { start: toMs(P.ini), end: null, L: P.L, c0: 10000, dca: 0, dcaMode: 'pesos', tc: { GOLD: 0.001 }, tax: { GOLD: 0.21 }, thresh: P.th, freq: fq });
  const n = D.n, K = D.ME.length - 1, last = D.t[n - 1];
  const rev = isRev(last, fq), me = lastBDm(last) === last;
  let pd = -1; for (let t = n - 2; t >= 0; t--) if (E.isDec(D, t, fq)) { pd = t; break; }
  if (fq === 'ws') { let pm = -1; for (let t = n - 2; t >= 0; t--) if (D.meIdx[t] >= 0) { pm = t; break; } const ew = full.events.filter((e) => e.wk && e.dec > pm).pop(); pd = ew ? ew.dec : pm; }
  const wV = clean(f(D.mIdx[pd], pd)), wN = clean(f(K, n - 1));
  const cur = full.dest;
  let pl = plan(cur, wN, P.th);
  // con un traspaso en camino no se hace otra revisión
  const aplica = rev && !full.pending && (fq !== 'ws' || me || (wN.NDX || 0) < (cur.NDX || 0) - P.th);
  if (rev && !aplica) pl = { ch: pl.ch, pairs: [] };
  // wA: cartera que sigue la aportación, la de la última revisión que ya tiene datos
  return { D, n, last, rev, me, wV, wN, wA: aplica ? wN : wV, cur, pl };
}
const S = senal(csv);
const hoy = process.env.HOY ? toMs(process.env.HOY) : process.env.HASTA ? nextBD(S.last) : (() => { const d = new Date(); return Date.UTC(d.getUTCFullYear(), d.getUTCMonth(), d.getUTCDate()); })();
// Última revisión entre los datos recientes. Si sus datos llegaron tarde o falló algún día la
// actualización, el aviso sale igual, hasta 3 días hábiles después del día de venta previsto.
// No se repite: antes de crear una incidencia se mira si ya existe una con el mismo título.
const atraso = (ms) => { let k = 0, x = nextBD(ms); while (x < hoy) { x = nextBD(x); k++; } return k; };
let tr = -1;
for (let t = S.n - 1; t >= 0 && S.n - t <= 8; t--) if (isRev(S.D.t[t], fq)) { if (atraso(S.D.t[t]) <= 3) tr = t; break; }
const SR = tr < 0 ? null : tr === S.n - 1 ? S : senal(corta(csv, S.D.date[tr]));
const desc = RN[P.rule] + ' (' + (P.rule === 'mom' ? P.n + ' meses' : P.rule === 'vol' ? 'volatilidad ' + Math.round(P.vt * 100) + ' %' : P.rule === 'bh' ? 'sin rotación' : P.n + ' meses' + (P.rule === 'combo' ? ' + volatilidad ' + Math.round(P.vt * 100) + ' %' : '')) + '), refugio ' + RF[P.ref] + (P.ref === 'TREND' ? ' (media de ' + P.rn + ' meses)' : P.ref === 'MM' ? '' : ' (subida en ' + P.rn + ' meses)') + ', ' + FQT[fq];
const pie = '\n\n---\nAviso automático de la actualización diaria (GitHub Actions) con estos ajustes: ' + desc + ', umbral del ' + pc(P.th, 0) + '. Se cambian en `config/alertas-rotacion.json`. Es una simulación con datos estimados, no asesoramiento financiero.';

const avisos = [];
if (SR && SR.rev && SR.pl.pairs.length) {
  const od = nextBD(SR.last), k = atraso(SR.last);
  avisos.push({
    title: 'Toca traspasar: revisión del ' + fd(SR.last),
    body: '**Revisión con el cierre del ' + fdl(SR.last) + '.**\n\n**Qué hacer:** pide la operación en cuanto leas esto. La estrategia supone que se vende el ' + fdl(od) + '.' +
      (k ? ' Este aviso llega ' + (k === 1 ? 'un día hábil' : k + ' días hábiles') + ' tarde porque los datos de ese cierre se retrasaron: no esperes más.' : '') + '\n\n' +
      SR.pl.pairs.map((p) => '- ' + opLine(p)).join('\n') +
      '\n\nCartera de la estrategia antes de decidir: ' + wtext(clean(SR.cur)) + '. Señal nueva: ' + wtext(SR.wN) + '.\n\n' +
      'El dinero tarda unos ' + P.L + ' días hábiles en llegar al fondo de destino y mientras tanto no rinde.' +
      (SR.pl.pairs.some((p) => p[0] === 'GOLD') ? ' La venta del ETC de oro con ganancia tributa; los traspasos entre fondos, no.' : '') +
      (P.ap && P.apm === 'pesos' && SR.me ? '\n\n**La aportación del mes** también cambia: ' + dcaHow(SR.wA) + '. Si el recordatorio decía otra cosa, vale esto.' : '') +
      '\n\nLos importes en euros para tu cartera están en la pestaña Alertas de la página: ' + PAGINA + '#alertas\n\nCierra esta incidencia cuando hayas hecho el traspaso.',
  });
}
if (P.ap) {
  // Recordatorio el último día hábil del mes, para pedir la aportación el primer día hábil del siguiente
  // (es cuando la compra el backtest). Si ese día falló la actualización, sale hasta 4 días después del
  // primer día hábil. Con el mismo título no se repite.
  const lb = lastBDm(hoy), f1 = firstBDm(hoy);
  const fb = hoy >= lb ? nextBD(lb) : hoy >= f1 && hoy <= f1 + 4 * DAY ? f1 : null;
  if (fb) {
    const m = new Date(fb), tarde = hoy >= fb;
    // cierre que decide el destino: el del último día hábil del mes anterior a la aportación
    const cierre = lastBDm(Date.UTC(m.getUTCFullYear(), m.getUTCMonth(), 0)), falta = P.apm === 'pesos' && S.last < cierre;
    // hora de Madrid a la que suele acabar la primera actualización del día
    const hora = new Date(fb + 12.5 * 36e5).toLocaleTimeString('es-ES', { timeZone: 'Europe/Madrid', hour: 'numeric', minute: '2-digit' });
    const cuando = !tarde ? 'Recordatorio: el ' + fdl(fb) + ' toca la aportación del mes.' : hoy === fb ? 'Hoy toca la aportación del mes.' : 'Toca la aportación del mes (era el ' + fdl(fb) + ').';
    avisos.push({
      title: 'Aportación de ' + MES[m.getUTCMonth()] + ' de ' + m.getUTCFullYear(),
      body: '**' + cuando + '** ' + (falta
        ? '**No la pidas todavía:** el fondo lo decide el cierre del ' + fdl(cierre) + ', que aún no está en los datos.\n\n' +
          'Mira la página ' + (tarde ? 'cuando tenga ese cierre' : 'el ' + fdl(fb) + ', hacia las ' + hora) + ':\n\n' +
          '- Si la señal no ha cambiado, ' + dcaHow(S.wA) + '.\n' +
          '- Si ha cambiado, la aportación va al fondo nuevo. Te llegará además un aviso «Toca traspasar».'
        : 'Qué hacer: ' + dcaHow(S.wA) + '.' +
          (P.apm === 'ndxrot' ? ' Si con las aportaciones el Nasdaq se pasa de su peso, la pestaña Alertas de la página, con tu cartera, te dirá cuánto traspasar.' : '')) +
        '\n\nPágina: ' + PAGINA + '#alertas\n\nCierra esta incidencia cuando la hayas hecho.',
    });
  }
}
if (process.env.PRUEBA) {
  avisos.push({
    title: 'Prueba de alerta (' + fd(hoy) + '): puedes cerrarla',
    body: '**Esto es una prueba: no tienes que hacer ninguna operación.** Así te llegarán los avisos de verdad.\n\n' +
      '**Si hoy fuera el día, te pediría esto** (con datos hasta el ' + fdl(S.last) + '):\n\n' +
      (P.ap ? '- Aportación del mes: ' + dcaHow(S.wA) + '.\n' : '') +
      '- Revisión de la cartera: ' + (S.pl.pairs.length ? S.pl.pairs.map(opLine).join(' ') : 'no hay que traspasar nada. La estrategia sigue con ' + wtext(clean(S.cur)) + '.') +
      '\n\nLa próxima revisión usa el cierre del ' + fdl(nextRev(S.last, fq)) + '. ' +
      (P.ap ? 'El recordatorio de la aportación se titula «Aportación de …». ' : '') +
      'Si una revisión pide mover dinero, el aviso se titula «Toca traspasar: revisión del …».' +
      '\n\nPágina: ' + PAGINA + '#alertas\n\nCierra esta incidencia cuando la hayas visto.',
  });
}

// ---------- GitHub ----------
async function main() {
  console.log('Datos hasta', S.D.date[S.n - 1], '| ' + desc + ' | señal:', wtext(S.wN), '| cartera:', wtext(clean(S.cur)) + ' | última revisión reciente:', SR ? fd(SR.last) + ' (' + (SR.pl.pairs.length ? 'pide traspasar' : 'sin cambios') + ')' : 'ninguna');
  if (cfg.activas === false) { console.log('Alertas desactivadas en config/alertas-rotacion.json'); return; }
  if (!avisos.length) { console.log('No toca operar: no se abre ninguna incidencia.'); return; }
  const repo = process.env.GITHUB_REPOSITORY, token = process.env.GITHUB_TOKEN;
  if (process.env.SECO || !repo || !token) { for (const a of avisos) console.log('\n[SECO] ' + a.title + '\n' + a.body + pie); return; }
  const owner = process.env.GITHUB_REPOSITORY_OWNER || repo.split('/')[0];
  const gh = async (method, url, body) => {
    const r = await fetch('https://api.github.com' + url, { method, headers: { Authorization: 'Bearer ' + token, Accept: 'application/vnd.github+json', 'X-GitHub-Api-Version': '2022-11-28', 'User-Agent': 'datos-mercado-alertas' }, body: body ? JSON.stringify(body) : undefined });
    if (!r.ok && !(method === 'POST' && url.endsWith('/labels') && r.status === 422)) throw new Error(method + ' ' + url + ' → ' + r.status + ' ' + (await r.text()));
    return r.status === 204 ? null : r.json();
  };
  await gh('POST', '/repos/' + repo + '/labels', { name: ETIQUETA, color: 'e0115f', description: 'Avisos de la página Rotación Nasdaq con fondos' });
  const prev = await gh('GET', '/repos/' + repo + '/issues?labels=' + ETIQUETA + '&state=all&per_page=100');
  const hechas = new Set((prev || []).map((i) => i.title));
  for (const a of avisos) {
    if (hechas.has(a.title)) { console.log('Ya existe:', a.title); continue; }
    const i = await gh('POST', '/repos/' + repo + '/issues', { title: a.title, body: a.body + '\n\n@' + owner + pie, labels: [ETIQUETA], assignees: [owner] });
    console.log('Incidencia creada:', i.html_url);
  }
}
main().catch((e) => { console.error(e.message); process.exit(1); });
