# Sesión de story mapping: estado y cómo retomarla

Este archivo sirve para continuar el story mapping en otra sesión sin perder el hilo.

## Estado actual

- **Fase:** 3 de 8 (columna vertebral o backbone), en curso. Fases 1 y 2 cerradas.
- **Modo:** preparación. Ivan es el único decisor; Claude facilita y puede proponer contenido, pero las decisiones son de Ivan.
- **Siguiente paso:** Ivan revisa el borrador de backbone propuesto (8 actividades en `story-map.json`): si suena a la historia real y si falta algo al principio o al final.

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

El contenido del mapa se escribe en inglés formal; la conversación puede ir en español.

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
