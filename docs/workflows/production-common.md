# ContentFlow — Protocolo común de producción (v1)

Este protocolo organiza la producción original de cualquier canal. No sustituye a la [guía de producción](../production-guide.md), a las guías editoriales de [canales](../../channels/README.md), a los contratos del pipeline ni a los requisitos de seguridad y aprobación. Consulta el [estado compartido](../workstreams/STATUS.md) antes de empezar.

## Elegir modo y entorno

| Modo | Orquestación | Coste | Estado |
|---|---|---|---|
| Asistido | ChatGPT/Codex y componentes locales | Suscripciones/límites de uso; servicios externos pueden consumir créditos | Flujo operativo |
| Autónomo | Python/LangGraph, APIs independientes y componentes locales | Tokens, créditos y otros costes de proveedores | En validación |
| Híbrido creativo | Combina los dos modos por etapa, conservando el mismo brief y guía | Depende de las etapas utilizadas | Protocolo, no orquestador automático validado |

En ausencia de una elección explícita, utiliza el modo asistido para producción editorial habitual; usa el autónomo cuando el objetivo sea validar la automatización. Cambiar de modo no debe activar nuevas llamadas de pago sin presupuesto autorizado. El modo híbrido creativo **no** significa despliegue cloud: por ahora la producción y el almacenamiento siguen locales; las APIs se ejecutan remotamente en sus proveedores. La futura infraestructura híbrida nube/local pertenece a ingeniería.

## Secuencia común

1. Inspeccionar estado real, guía/perfil/manifest del canal, recursos originales y antecedentes disponibles. No cambiar identidades ni voces de otro canal. Para una obra original, proponer y rankear cinco ideas nuevas sin adaptar un episodio anterior salvo petición explícita. Investigar hechos y conservar fuentes; potencial de retención es una hipótesis.
2. Seleccionar idea con el usuario; registrar brief, fuentes, restricciones, objetivo y modo. Escribir guion y revisar hook, causalidad, humor, claridad, hechos y adecuación al canal. Aprobar la versión exacta antes de locución.
3. Diseñar el plan visual y storyboard. Reusar assets propios/autorizados con procedencia, poses y expresiones; no sustituir recursos ausentes sin aviso. Validar visualmente, incluyendo cues y subtítulos, y solicitar aprobación en los hitos de la guía.
4. Generar voz mediante ElevenLabs API cuando esté autorizada y configurada, con la voz del canal. No usar navegador para sintetizar. No asumir que una integración de ChatGPT equivale a una clave independiente de Python. Confirmar presupuesto antes de nuevas llamadas facturables.
5. Montar con Remotion/FFmpeg y recursos locales. Revisar la salida real, legibilidad, narración, continuidad, audio, subtítulos y formato. Los contratos y una muestra silenciosa no equivalen a vídeo completo ni a aprobación editorial. Si un control de seguridad bloquea una acción, no eludirlo: registrar y derivar a ingeniería.
6. Obtener aprobación del corte final y del destino exacto antes de publicación; nunca publicar o programar por defecto. Preservar derechos, evidencias, conformidad y disclosures de plataforma según la guía.
7. Guardar evidencia por episodio y registrar feedback útil: modo y herramientas por etapa, versión de guion y plan, modelos (si se conocen), intentos, tokens, costes estimados frente a facturas, tiempo, assets, iteraciones, fallos e intervención humana. No confundir simulación con producción ni retención potencial con métricas reales. Mantener claves, episodios privados, audio/vídeo y logs sensibles fuera de GitHub.

## Handoffs

[Asistido](production-assisted.md) y [autónomo](production-agentic.md) comparten brief, guías, recursos, contratos y revisión. En modo híbrido creativo, asigna explícitamente cada etapa a uno de ellos antes de ejecutarla; conserva artefactos compatibles y registra qué cambió. Si un componente autónomo falla, informa y conserva la evidencia. No presentar una corrección manual como éxito autónomo; en un benchmark A/B, no cambiar de brazo en silencio.

Las deficiencias del sistema se trasladan a [ingeniería](engineering-development.md) mediante el registro compartido, sin reescribir la arquitectura durante una producción rutinaria. Los detalles privados permanecen en el episodio local; solo publicar en documentación compartida resúmenes no sensibles.

## Prompt breve

> Produce un vídeo original para CANAL en modo MODO. Lee este protocolo, el específico del modo, la guía del canal y el estado compartido. Empieza por cinco ideas originales y su ranking, y respeta los gates editoriales y el presupuesto.
