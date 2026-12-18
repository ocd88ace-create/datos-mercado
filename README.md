# datos-mercado

Históricos diarios de cierre (Yahoo Finance; Nasdaq-100 desde FRED) que lee el HTML «Seguimiento de activos».

- `data/<ACTIVO>.csv`: columnas `date,close`. Los ETF usan precio ajustado (con dividendos reinvertidos); los índices, solo precio.
- `data/meta.json`: fecha de la última actualización y último cierre de cada activo.
- `scripts/actualizar.py`: baja los cierres nuevos y fusiona. Lo ejecuta una tarea diaria.

Son datos de mercado públicos de uso personal; Yahoo no ofrece API oficial gratuita.
No es asesoramiento financiero.
