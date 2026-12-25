# ContentFlow — Protocolo de desarrollo de ingeniería (v1)

Lee [estado compartido](../workstreams/STATUS.md), [AI Engineering](../workstreams/ai-engineering.md), [arquitectura](../architecture-and-decisions.md), [validación real](../phase4-real-validation.md) y README. Trabaja sobre el repositorio compartido y preserva las líneas de producción; no crees pipelines o copias independientes por chat.

## Objetivos y prioridades

- Sistema audiovisual automatizado multicanal y proyecto de portfolio AI Engineering/FDE y Advanced Individual Study.
- Prioridad: validar fase 4 mediante vídeos reales, A/B controlado, calidad, costes, latencia, llamadas e intervención humana. Mantener las vías de producción [asistida](production-assisted.md), [autónoma](production-agentic.md) e híbrida creativa operables según su madurez.
- Evolucionar MCP, RAG, operaciones locales, reproducibilidad y documentación solo cuando aporten valor. Diferenciar prototipos, tests simulados, resultados reales y pendientes.
- Separar modo de producción de modo de despliegue. Actualmente local con proveedores remotos; evaluar arquitectura híbrida nube/local más adelante con evidencia de necesidad, seguridad, egress, coste y fiabilidad. No contratar infraestructura por defecto.

## Método

1. Auditar el código, pruebas, rama local y PR vigente; usar estado remoto real y no suponer que la copia local está limpia. Mantener cambios de otros chats y no fusionar PRs ni cambiar ramas indiscriminadamente.
2. Priorizar tareas derivadas de fallos o feedback de producción. Reusar componentes; definir contratos y criterios de aceptación. Mantener compatibilidad con el flujo actual.
3. Ejecutar directamente comandos seguros y pruebas cuando sea posible. Usar agentes en paralelo si se ha solicitado/autorizado y existen tareas independientes. No eludir denegaciones de seguridad; investigar mediante medios autorizados y solicitar intervención específica si procede.
4. Añadir tests, documentación y mediciones reproducibles; no inventar benchmarks ni atribuir éxitos de mocks a producción. Comparar estimaciones de coste con facturas solo si existen datos y acceso. Revisar presupuesto antes de nuevos gastos.
5. Mantener secretos fuera de Git, no subir episodios privados, assets pesados ni artefactos sensibles. Compartir cambios de código/documentación de forma incremental, verificando el diff y evitando sobrescribir el trabajo concurrente.
6. Registrar el handoff en STATUS.md con evidencia, decisión, riesgo y siguiente paso. Explicar competencias de ingeniería demostradas; no afirmar progreso sin verificación.

El chat de producción puede seguir avanzando con la vía asistida mientras se valida la autónoma. Los cambios de guías, schemas y contratos deben ser deliberados y compatibles.

## Prompt breve

> Continúa el desarrollo de ContentFlow siguiendo engineering-development.md y STATUS.md. Audita el estado local y remoto, prioriza la validación real y resuelve los bloqueos sin comprometer la producción actual. Ejecuta las tareas directamente cuando sea posible, y solicita intervención solo para decisiones, permisos, credenciales o gastos necesarios.
