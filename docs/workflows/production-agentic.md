# ContentFlow — Modo de producción autónomo (v1)

Lee el [protocolo común](production-common.md), [workflow multiagente](../agentic-workflow.md), [validación real](../phase4-real-validation.md), [evaluación](../evaluation-and-observability.md), [conocimiento](../phase6-knowledge-foundations.md) y el estado compartido. Inspecciona la CLI real, los perfiles y el mecanismo de carga del entorno antes de ejecutar. Este modo experimental usa Python/LangGraph y APIs independientes, con render y almacenamiento locales.

## Plan y ejecución

- Verifica presencia (sin revelar valores) de claves/configuración de OpenAI y ElevenLabs, modelo, voz específica y herramientas locales. No confundir un check de metadatos con generación/billing verificados. Comprobar presupuesto y límites por ejecución, modelo, agente e iteraciones; no asumir saldo de una estimación anterior.
- Usa investigación respaldada por fuentes y ranking de ideas nuevas, writer-critic y visual planner-critic según el workflow implementado. Si la investigación externa o tool discovery no están integrados, tratarla como entrada explícita; no fingir autonomía. RAG es opcional, acotado y limitado al canal; el historial no es fuente factual ni autorización.
- Preserva brief, guía, prompts/versiones, políticas, checkpoints, estados creativos y artefactos. Resuelve un plan validado y recursos autorizados; los checkpoints no equivalen a aprobación. No pasar por alto el script/visual rechazado ni automatizar voz o publicación sin aprobación.
- Después de aprobación, ejecuta la voz independiente y el render local solo si el entorno y los controles lo permiten. Verifica audio, streams, dimensiones, decodificación y revisión editorial del MP4 real. Registrar bloqueos y fallos; no repetir ejecuciones rechazadas por seguridad.
- Mide intentos incluyendo fallos/replays, tokens, modelo, coste estimado según tarifas versionadas, latencia, iteraciones, calidad, intervención humana y estado de cada gate. Costes de proveedores no cubiertos, facturas, voz y render deben figurar aparte o como desconocidos.

## Comparaciones

Cuando el objetivo sea investigación A/B, usa el mismo brief, guía, estado de fuentes y restricciones para todos los brazos; controla routing, caché y presupuesto, anota diferencias y no mezcles reparaciones humanas con resultados autónomos. Una evaluación sintética, una muestra, o una puntuación de un juez no es garantía de calidad real. Usa comparaciones ciegas cuando se pueda; no declarar un ganador sin pares evaluados.

En modo híbrido creativo, entrega al asistido artefactos y fallos identificados, sin ocultar el cambio de método. No introducir nuevos gastos o infraestructura por defecto.

## Prompt breve

> Produce un nuevo vídeo original para Wait Why en modo autónomo, siguiendo production-common.md y production-agentic.md. Audita la disponibilidad real y el presupuesto. Empieza por ideas y ranking; conserva evidencia y espera aprobación antes de la voz o publicación.
