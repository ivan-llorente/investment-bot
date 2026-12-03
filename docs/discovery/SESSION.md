# Sesión de story mapping: estado y cómo retomarla

Este archivo sirve para continuar el story mapping en otra sesión sin perder el hilo.

## Estado actual

- **Fase:** story mapping completado (fases 1 a 8). Exchange acordado: Kraken, futuros de BTC y ETH.
- **Modo:** preparación. Ivan es el único decisor; Claude facilita y puede proponer contenido, pero las decisiones son de Ivan.
- **Siguiente paso:** Ivan prepara el servidor, Tailscale, Telegram, el aviso de inactividad y su passkey (guía: https://claude.ai/artifact/M5zzcXZjYYYP2omqfwyyNR). Al arrancar: fijar el día de inicio y comprobar contra Kraken real la primera ejecución. Pendiente de Ivan: criterios para pasar a dinero real (historia 6) y periodos y formato para su gestor (historia 7, hay una propuesta construida).

## Proceso acordado

1. **Story mapping:** encuadre, actores, columna vertebral (backbone), tareas, exploración, cortes (now / next / later), riesgos y mapa final.
2. **Backlog priorizado** de user stories, sacado del primer corte.
3. **Example mapping** de cada historia antes de implementarla: reglas, escenarios concretos y preguntas abiertas.
4. **Implementación** con TDD, historia a historia.

## Archivos

| Archivo | Contenido |
| --- | --- |
| `story-map.json` | Estado completo del mapa: encuadre, actores, backbone, cortes, glosario, decisiones, supuestos, preguntas y aparcamiento. Es la fuente de verdad |
| `SESSION.md` | Este archivo: fase actual y siguiente paso |
| `agentic-trading-bot.html` / `.md` | El mapa renderizado a partir de `story-map.json`, para verlo (HTML) o pegarlo en otras herramientas (Markdown) |

El contenido del mapa se escribe en inglés formal; la conversación puede ir en español.

## Fuente de requisitos y regla de trabajo

El documento de diseño hace de PRD: las tareas y reglas salen de él. Antes de preguntar a Ivan, leerlo; preguntar solo lo que no esté capturado.

**Regla (Ivan, 2026-12-01): cada vez que se vaya a decidir algo, se valida contra el documento de diseño y contra las decisiones de `story-map.json`, siempre.** Si una propuesta se aparta de ellos, se dice explícitamente y decide Ivan; nunca se introduce una cifra o un criterio que contradiga lo ya decidido.

## Referencias

- Documento de diseño (explicación y diseño técnico): https://claude.ai/artifact/UqApWEJc7R5L94MWRC28kv
- El diseño técnico orienta, pero el mapa se construye desde el viaje del usuario, no desde la arquitectura.

## Historial

| Fecha | Qué se hizo |
| --- | --- |
| 2026-12-01 | Se vacía el repo, se acuerda el proceso y se empieza la fase 1. Primeras respuestas al encuadre: problema, usuario y resultado |
| 2026-12-01 | Encuadre ampliado: operar también en mercados bajistas, límite de pérdida del 10%, fuera de alcance el SaaS (de momento), y por qué ahora: aprovechar el mercado alcista |
| 2026-12-01 | Encuadre cerrado: éxito = beneficio neto operando a favor del mercado (no acumulación), temporalidades intradía y diaria, prueba real con 100 € en la que perder 10 € obliga a revisar |
| 2026-12-01 | Fase 2 cerrada: actores Ivan (principal), la IA, el exchange y Hacienda. Ivan no diseña estrategias: se las pide a la IA y decide. Borrador de backbone propuesto |
| 2026-12-01 | Fase 3 cerrada: el diseño de estrategias queda fuera del producto (se hace en desarrollo con Claude), como ya decía el documento de diseño. Backbone de 7 actividades acordado |
| 2026-12-01 | Borrador de tareas, exploración y cortes (now / next / later) a partir del documento de diseño, y primer render del mapa |
| 2026-12-01 | Kraken acordado como exchange. Fase 7 (supuestos y preguntas) cerrada y mapa final renderizado |
| 2026-12-01 | Backlog del corte now (6 historias) y borrador de example mapping de la historia 1 |
| 2026-12-01 | Historia 1 refinada: Ivan acepta las recomendaciones (diaria, 30 operaciones mínimo, caída máxima del 25%, toda la historia disponible) |
| 2026-12-01 | Corrección en la historia 1: la caída máxima admitida pasa del 25% al 10%, en línea con el límite de la prueba real y las reglas de riesgo del diseño (máximo 1% por operación) |
| 2026-12-01 | Revisión de la historia 1 y del backlog contra el documento de diseño: validación con CPCV, Deflated Sharpe y PBO (obligatorios en el diseño), salidas de la capa de tendencia, coste de liquidación, datos obsoletos, paradas automáticas y límites de riesgo de cartera. Pendiente: decisión sobre el universo diversificado |
| 2026-12-01 | ETH descartado. El universo de la línea base queda pendiente: BTC más mercados por elegir |
| 2026-12-01 | Universo acordado: BTC, SOL, LINK, NEAR, XRP, XLM, AAVE y PAXG. Se empieza solo con cripto; los mercados no cripto, en un corte posterior. Historia 1 desbloqueada |
| 2026-12-02 | Descarga del histórico de Kraken (velas diarias y funding) para los 8 mercados mediante GitHub Actions, con tests. Hallazgo: el funding público solo llega desde noviembre de 2025 |
| 2026-12-02 | Decidido: el funding anterior a noviembre de 2025 se reconstruye a partir de la prima mark/spot y se contrasta con el año de funding real |
| 2026-12-02 | Ivan permite datos de cualquier fuente; Kraken sigue siendo el venue cuyos costes se simulan. Cada fila guarda su origen |
| 2026-12-02 | Histórico ampliado desde 2020 con el archivo público de Binance, y precios mark y spot de Kraken. Comparación de fuentes de funding: Binance para 7 mercados, reconstrucción mark/spot para PAXG |
| 2026-12-02 | Historia 1 implementada con TDD (motor propio, decidido por Ivan; Nautilus en la historia 2). Informe en `reports/story-1-validation.md`: la estrategia base no pasa (caída máxima 21,7%, PBO 20,6%, Deflated Sharpe 94,3%) |
| 2026-12-02 | Historia 2, pasos 1 y 2: régimen y funding como especialistas que solo reducen o vetan. Bajan el beneficio (88,7% → 25,7%) sin bajar la caída máxima |
| 2026-12-02 | Historia 2, pasos 3 y 4: open interest (Kraken, desde 2023-03) y cross-market (VIX/VIX3M y S&P 500). Recuperan unos 4 puntos sobre el paso de funding; ninguno pasa. Corregido: se descartaba la vela del día de descarga, que aún no ha cerrado |
| 2026-12-02 | Diagnóstico de la caída máxima: sangrado lento en el lateral de cripto de 2024, repartido entre los siete mercados correlacionados; los stops funcionan. Falta el límite de exposición a BTC del documento de diseño. Cada familia medida sola sobre la base: open interest pasa Deflated Sharpe (97,8%) y PBO (6,7%) y baja la caída a 18,5% |
| 2026-12-02 | Límite de exposición a BTC (del documento de diseño) implementado y medido: apenas ayuda (caída mínima 17,7% junto a open interest). La exposición neta de la base ya es baja; la caída viene de entrar en tendencias que se apagan |
| 2026-12-02 | Disparador de entrada en velas de 4 horas (retroceso a la zona de valor y ruptura tras compresión) y stop por estructura, del documento de diseño. El retroceso con stop por ATR baja la caída en las 12 variantes; el stop por estructura la sube. Ninguna combinación baja del 10% sin ver la historia. Hallazgo: la volatilidad real de la base es tres veces la objetivo del 5% |
| 2026-12-02 | Volatilidad objetivo corregida (aprobado por Ivan): el tamaño se calcula con la volatilidad prevista de la cartera. La volatilidad real baja al 5,6–7,2%. La base sola ya casi no gana; con la entrada por retroceso y open interest, la caída baja al 8,1% y el PBO al 8,7%. Veredicto: no concluyente |
| 2026-12-02 | Régimen alcista/bajista de BTC y confirmaciones del retroceso. El régimen mantiene la caída en 8,9% y baja el PBO al 2%; las confirmaciones empeoran el resultado. Todas las variantes (852) se guardan en `reports/story-2-trials.csv` |
| 2026-12-02 | Hoja con todos los pasos y las 852 variantes probadas, para consultarlas fuera del repo: https://claude.ai/artifact/Etk7cGPrKJvYfw8iK18RWA (la fuente sigue siendo `reports/story-2-computed-values.json` y `reports/story-2-trials.csv`) |
| 2026-12-02 | Historia 3 refinada (simulación en vivo, en modo sombra en GitHub Actions, con dos configuraciones y el contrafactual sin especialistas). Pendiente de la revisión de Ivan |
| 2026-12-02 | Historia 3: Ivan decide que la simulación la haga el mismo servicio que operará con dinero real (interruptor simulación/real), con el motor propio y en la VPS. GitHub Actions descartado |
| 2026-12-02 | Ivan sube el riesgo: límite de pérdida del 20% y volatilidad objetivo del 10%. Con eso, el retroceso en 4 horas con open interest da un 120,9% y una caída del 14% en datos no vistos, con PBO del 1,2% (no concluyente por el Deflated Sharpe). El disparador en velas de 1 hora sale claramente peor y no pasa |
| 2026-12-02 | Servicio de simulación construido con TDD (datos en vivo de Kraken, repetición desde el día de inicio, datos parados, comparación con el backtest, página de resultados, avisos por Telegram). Se simulan A, B (4 horas) y C (1 hora), más el contrafactual sin especialistas. Falta que Ivan prepare el servidor |
| 2026-12-02 | Entrada con orden limitada medida: al cierre del disparador casi nunca queda en el libro (no ahorra costes); en la zona de valor ahorra más de la mitad de los costes pero el beneficio cae de 134% a 35–43%. Se mantienen las entradas a mercado. Historia 4 refinada, en revisión |
| 2026-12-02 | Ivan pide la web completa. Historia 8 refinada: pantallas de estado, decisiones y mercado; control va con la historia 5, y agentes, aprobaciones y chat con el corte de la IA. En revisión |
| 2026-12-02 | Boceto de la web de la historia 8 (resumen, decisiones, mercado) con datos de ejemplo: https://claude.ai/artifact/1y14FPGFqhq4WLnRidShLS. Pendiente de los cambios de Ivan |
| 2026-12-02 | Historia 8 construida con TDD: el estado del servicio guarda lo que muestra la web, API de solo lectura (FastAPI) con actualizaciones en vivo, y app React para el móvil (resumen, decisiones, mercado) en el mismo contenedor. Sustituye a la página mínima. Pendiente del servidor |
| 2026-12-02 | Historia 4 construida (avisos de entradas, salidas y stops de A; resumen diario a las 8:00 con vetos). Historia 5 en parte: parada automática por el límite de pérdida, parar y reactivar a mano, políticas cerrar o congelar, visible en la web. Historias 6 y 7 refinadas, en revisión |
| 2026-12-02 | Parar desde el móvil por las dos vías (Telegram y web con passkey); la parada automática cierra. Resultados por periodo y libro para la declaración (casilla 1626, investigado). Cliente de Kraken para el dinero real, aún sin probar contra Kraken. Marca de operaciones por debajo del mínimo de Kraken con sus especificaciones |
| 2026-12-03 | Ivan pide experimentar con IA. Historia 9 refinada: un agente revisa cada operación de A y propone multiplicador o veto, en modo sombra («A con agente» al lado de A), con cada llamada registrada y medido decisión a decisión. En revisión |
| 2026-12-03 | Historia 9 aceptada con las propuestas y construida con TDD: analista de régimen (Sonnet 5.5) y estratega (Opus 5.5) revisan cada setup de A; «A con agente» corre al lado de A, cada llamada queda registrada, la repetición reutiliza las respuestas, sin respuesta no entra, presupuesto de 10 € al mes, y la comparación decisión a decisión está en el resumen y en la web. Falta la clave de Anthropic en el servidor |
| 2026-12-03 | El servicio en vivo descarga VIX/VIX3M (Cboe) y S&P 500 (FRED) como el backtest y se los da a los especialistas y al agente; aviso si una serie se queda vieja. Corregido el fallo de la correlación en ventanas sin movimiento |
