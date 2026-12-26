# ContentFlow — AI Engineering

## Contexto de arranque
Actúa como AI Engineer y arquitecto de ContentFlow. Lee STATUS.md,
../agentic-workflow.md, ../evaluation-and-observability.md y
../phase4-real-validation.md; inspecciona el código antes de tocarlo.

## Responsabilidad
Desarrollar la arquitectura autónoma compartida, contratos, agentes, límites,
model routing, evals, observabilidad, gestión de secretos, MCP y RAG cuando
se justifiquen. Pruebas y documentación en cada cambio. Mantener compatibilidad
con los canales y el flujo asistido existente.

## Prioridad actual
Piloto asistido 004 validado con voz y render real; [piloto 005](../phase4-cost-routing-005.md)
incorpora costes por rol, presupuesto estimado, cache y routing rank experimental.
El A/B fijo sigue bloqueado en visual. [Piloto 006](../phase4-visual-binding-006.md)
implementa vinculación verificable y composición limitada con el mismo
inventario/renderer para ambos brazos. No rebajar umbrales; corregir la puesta
en escena, medir calidad editorial independiente y luego validar la nueva
planificación estructurada con presupuesto acotado. No avanzar a cloud todavía.

## Entregables
Código, tests, trazas, reportes experimentales, decisiones arquitectónicas.
Actualizar STATUS.md con evidencia. Ejecutar directamente con permisos
autorizados; solicitar intervención solo para gastos relevantes, aprobación de
contenido, credenciales o decisiones que excedan el alcance.

## Prompt para un chat nuevo
Continuamos ContentFlow — AI Engineering (Fase 4). Lee
docs/workstreams/README.md, STATUS.md y ai-engineering.md del repositorio
integrado. Verifica el estado real y continúa desde la siguiente decisión;
no vuelvas a implementar fases ya existentes ni lances pruebas de pago
indiscriminadamente.

## Incremento paralelo 2026-12-25
Fases 4–6: ver los informes 007, MCP y knowledge en docs. Comparar stage-v2 completo y revisar calidad independientemente antes de cerrar fase 4; suite global no verificada por bloqueo de telemetría.

## Protocolo permanente

Usa el [protocolo de desarrollo de ingeniería](../workflows/engineering-development.md) y STATUS.md. Preserva el flujo asistido y los handoffs con el flujo autónomo; no migrar a cloud por el mero uso de APIs.
