# ContentFlow — Modo de producción asistido (v1)

Lee primero el [protocolo común](production-common.md), la [guía de producción](../production-guide.md), el estado compartido y el perfil/guía del canal. Este modo preserva el flujo creativo existente de ChatGPT y Codex; no requiere que el pipeline multiagente completo esté validado.

## Ejecución

- ChatGPT coordina investigación, ideas, ranking, guion, revisión editorial y planificación visual; usa herramientas conectadas pertinentes cuando estén disponibles y autorizadas. Comprueba fuentes de hechos y evita duplicar episodios.
- El usuario selecciona la idea y aprueba el guion/visual según los hitos del canal. No se pierde la posibilidad de ajustar creativamente cada escena.
- Aprovecha el catálogo y los recursos reutilizables, el formato de brief/plan y los validadores del repositorio cuando corresponda. Usa la voz aprobada vía ElevenLabs API/integración autorizada, no automatización del navegador.
- Ejecuta el montaje y las comprobaciones locales directamente cuando los permisos permitan hacerlo. No pedir al usuario que ejecute scripts rutinarios.
- Inspecciona la salida audiovisual real, obtiene aprobación del corte final y conserva publicación manual/expresamente autorizada.

## Costes y trazabilidad

El modo aprovecha suscripciones y límites de ChatGPT/Codex; no presupone consumo cero ni que la integración de voz sea gratuita. No activar APIs independientes de pago sin presupuesto autorizado. Registra el método real, herramientas, revisiones y coste conocido; si no hay telemetría de tokens, coste o número de llamadas, registra desconocido en lugar de cero.

En modalidad híbrida creativa puede entregar el brief aprobado, guion, plan o revisión a componentes autónomos compatibles. Etiquetar cada etapa y no atribuir intervención manual a agentes autónomos.

## Prompt breve

> Produce un nuevo vídeo original para Wait Why en modo asistido. Sigue production-common.md y production-assisted.md, además de la guía del canal. Propón cinco ideas y recomiéndame una; conserva los hitos de aprobación y reutiliza recursos.
