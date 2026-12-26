# datos-mercado

Históricos diarios de mercado para tres páginas de seguimiento personal.

## Seguimiento de activos

Cierres diarios (Yahoo Finance; Nasdaq-100 desde FRED) que lee el HTML «Seguimiento de activos».

- `data/<ACTIVO>.csv`: columnas `date,close`. Los ETF usan precio ajustado (con dividendos reinvertidos); los índices, solo precio.
- `data/meta.json`: fecha de la última actualización y último cierre de cada activo.
- `scripts/actualizar.py`: baja los cierres nuevos y fusiona.

## Rotación Nasdaq con fondos

Página `rotacion/index.html`: estrategia que tiene un fondo indexado al Nasdaq-100 y, cuando pierde tendencia o se vuelve muy volátil, traspasa parte del dinero a un fondo de bonos euro o monetario. Pestañas: Hoy (señal y traspasos en euros para tu cartera), Alertas (qué vender y comprar en cada momento, próximas revisiones y aportaciones), Rotaciones (cuándo rota y comparación de la revisión mensual con la semanal), Backtest desde 1999 frente a mantener el fondo, Pruebas de robustez, Fondos concretos y Método. Cada ajuste tiene una ventana de ayuda; las aportaciones mensuales pueden repartirse como la cartera, ir al Nasdaq para que la revisión siguiente las reparta o ir al Nasdaq sin rotar.

- Se publica con GitHub Pages (rama `main`, carpeta raíz) en `https://ocd88ace-create.github.io/datos-mercado/rotacion/`.
- `data/rotacion/historico.csv`: índices diarios en euros (base 100 el 07/08/1997, rentabilidad total bruta; las comisiones las aplica la página): `NDX` fondo Nasdaq-100 sin cubrir, `EGB` bonos de gobierno de la zona euro, `MM` monetario, `GOLD` oro, `WORLD` MSCI World, más `EURUSD` y `NDX_USD` (índice de precio).
- `scripts/rotacion.py`: añade los días nuevos con Yahoo Finance (QQQ, GC=F, MSCI World) y el BCE (cambio de referencia, €STR, curva de tipos cupón cero).
- `scripts/rotacion_historico.py`: referencia de cómo se construyó el histórico la primera vez.

### Alertas por correo

`scripts/alertas.js` (Node) calcula la señal con el mismo motor de la página, que lee de `rotacion/index.html`. Si la última revisión pide mover dinero, abre una incidencia con la etiqueta `alerta-rotacion`, asignada al dueño del repositorio, y GitHub la envía por correo. El motor se salta los festivos del BCE que trae el archivo, así que la simulación y los avisos usan las mismas fechas. Si falta el archivo de ajustes, usa unos de reserva iguales y lo avisa en la ejecución. No repite una incidencia con el mismo título y, si los datos de un cierre llegan tarde, avisa igual hasta 3 días hábiles después.

- `config/alertas-rotacion.json`: estrategia que siguen las alertas, recordatorio opcional de la aportación el último día hábil de cada mes (para pedirla el primer día hábil del siguiente, que es cuando compra el backtest; el fondo lo confirma el cierre de fin de mes, que llega ese primer día) y `activas: false` para apagarlas. El repositorio es público: no guarda importes y las incidencias no los llevan.
- La página usa esos ajustes la primera vez que se abre en un navegador y guarda en ese navegador lo que se cambie. Si lo que se ve no coincide con lo que siguen los correos, lo avisa arriba, en todas las pestañas con ajustes, con un botón para volver. Dentro lleva una copia de esos ajustes (`CFG0`), que solo se usa si no puede leer el archivo, como en una copia suelta de la página.
- El correo llega si en GitHub tienes activadas las notificaciones por correo (Settings → Notifications) y sigues el repositorio, que es lo normal en los tuyos.
- Para comprobarlo: Actions → «Actualizar datos» → «Run workflow» con «Crear además una incidencia de prueba» marcado. El correo dice qué tocaría hacer si hoy fuera el día.
- Pruebas en local: `SECO=1 HASTA=2026-11-30 node scripts/alertas.js` escribe en pantalla lo que haría con los datos hasta esa fecha.

## Materias primas: arranque A-B-C

Página `materias/index.html`: sirve para 30 materias primas y cestas (oro, plata, cobre, petróleo, gas, trigo, café…) con ETC y ETF reales, en euros y sin apalancar. No usa la estrategia de la rotación Nasdaq: busca el momento de compra y después mantiene siempre. Compra en la letra C de la estructura de arranque, en intervalos de día, semana o mes:

- A, el suelo: el cierre más bajo de los últimos 12 meses (día), 2 años (semana) o 3 años (mes).
- B, el rebote: sube desde A al menos 1,5 veces lo que esa materia prima suele moverse en un mes.
- C, el segundo suelo: devuelve al menos un tercio de la subida sin perder A. Se confirma cuando recupera un tercio de lo que cayó de B a C y se compra al cierre de la siguiente sesión con precio. Un nuevo mínimo del periodo anula la estructura y pasa a ser A.

Pestañas: Hoy (fase, niveles y qué hacer), Todas (las 30 en los tres intervalos y si compensa mantener cada una siempre), Backtest desde 2008 con costes e impuestos (comprando en la C, comprando ya, con la regla anterior con salidas y solo en el monetario), Señales (cada C y qué pasó después), Pruebas, Productos con ISIN y Método, que incluye el mismo indicador en Pine para TradingView.

- Se publica en `https://ocd88ace-create.github.io/datos-mercado/materias/`. Con `?m=` y `?i=` se abre en una materia prima y un intervalo concretos (`D`, `S` o `M`); por ejemplo, `?m=PHAG&i=S` para la plata en semana.
- `data/materias/historico.csv`: precio de cierre en euros de cada producto (la clave es su símbolo en Londres o Milán), más `MM`, `EGB` y `EURUSD`, copiados de la rotación. `MM` es el monetario, donde espera el dinero; `EGB`, los bonos euro que usa la comparación con la regla anterior. Un precio igual al del día anterior significa que ese día no hubo cierre (fiesta, sin operaciones o fallo de Yahoo): la página no lo cuenta ni como vela ni como día de compra.
- `data/materias/meta.json`: última actualización y último precio de cada producto. Si uno deja de cotizar más de 7 días, la página lo avisa.
- `scripts/materias.py`: recalcula las últimas 15 sesiones y añade las nuevas con Yahoo Finance; con `--todo` reconstruye el histórico desde 2008. Hay que ejecutarlo después de `scripts/rotacion.py`. Decide si un precio es válido solo con los datos de ese día y el último aceptado, nunca con los siguientes, para que las pruebas vean lo mismo que se habría visto entonces. Si Yahoo no da un cierre reciente, usa el último precio de ese día en su serie por horas.
- No tiene alertas por correo: las de `scripts/alertas.js` son solo de la rotación Nasdaq.
- Las cifras de la pestaña Pruebas son fijas, calculadas el 26/12/2026.

## Actualización automática

`.github/workflows/actualizar.yml` ejecuta los tres scripts de lunes a sábado a las 11:40 y a las 13:15 UTC (GitHub suele empezar entre 30 y 50 minutos tarde), guarda los cambios en `data/` y después lanza las alertas por correo. También se puede lanzar a mano desde la pestaña Actions («Run workflow»).

Si el BCE o Yahoo no responden, la rotación Nasdaq no añade días y la ejecución siguiente recupera los que falten: la ejecución queda en verde, con un aviso en su resumen. Solo termina en error, y GitHub avisa por correo, cuando faltan dos días hábiles de datos o más. Un fallo en las materias primas no detiene el resto ni marca la ejecución como errónea: la página indica desde cuándo no se actualiza.

Son datos de mercado públicos de uso personal; Yahoo no ofrece API oficial gratuita.
No es asesoramiento financiero.
