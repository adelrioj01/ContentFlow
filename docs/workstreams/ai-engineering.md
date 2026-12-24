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
El A/B fijo sigue bloqueado en visual; no rebajar umbrales ni gastar en más
reintentos hasta vincular recursos visuales estructurados y evaluar ambos
brazos con el mismo inventario/renderer. No avanzar a cloud todavía.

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
