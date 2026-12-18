# datos-mercado

Históricos diarios de mercado para dos páginas de seguimiento personal.

## Seguimiento de activos

Cierres diarios (Yahoo Finance; Nasdaq-100 desde FRED) que lee el HTML «Seguimiento de activos».

- `data/<ACTIVO>.csv`: columnas `date,close`. Los ETF usan precio ajustado (con dividendos reinvertidos); los índices, solo precio.
- `data/meta.json`: fecha de la última actualización y último cierre de cada activo.
- `scripts/actualizar.py`: baja los cierres nuevos y fusiona.

## Rotación Nasdaq con fondos

Página `rotacion/index.html`: estrategia que tiene un fondo indexado al Nasdaq-100 y, cuando pierde tendencia o se vuelve muy volátil, traspasa parte del dinero a un fondo de bonos euro o monetario. Pestañas: Hoy (señal y traspasos en euros para tu cartera), Alertas (qué vender y comprar en cada momento, próximas revisiones y aportaciones), Rotaciones (cuándo rota y comparación de la revisión mensual con la semanal), Backtest desde 1999 frente a mantener el fondo, Pruebas de robustez, Fondos concretos y Método. Cada ajuste tiene una ventana de ayuda; las aportaciones mensuales pueden repartirse como la cartera, ir al Nasdaq para que la revisión siguiente las reparta o ir al Nasdaq sin rotar.

- Con GitHub Pages activado (rama `main`, carpeta raíz) se abre en `https://ocd88ace-create.github.io/datos-mercado/rotacion/`.
- `data/rotacion/historico.csv`: índices diarios en euros (base 100 el 07/08/1997, rentabilidad total bruta; las comisiones las aplica la página): `NDX` fondo Nasdaq-100 sin cubrir, `EGB` bonos de gobierno de la zona euro, `MM` monetario, `GOLD` oro, `WORLD` MSCI World, más `EURUSD` y `NDX_USD` (índice de precio).
- `scripts/rotacion.py`: añade los días nuevos con Yahoo Finance (QQQ, GC=F, MSCI World) y el BCE (cambio de referencia, €STR, curva de tipos cupón cero).
- `scripts/rotacion_historico.py`: referencia de cómo se construyó el histórico la primera vez.

## Actualización automática

`.github/workflows/actualizar.yml` ejecuta los dos scripts de lunes a sábado a las 13:15 UTC y guarda los cambios en `data/`. También se puede lanzar a mano desde la pestaña Actions («Run workflow»).

Son datos de mercado públicos de uso personal; Yahoo no ofrece API oficial gratuita.
No es asesoramiento financiero.
