# ContentFlow — Organización de conversaciones y líneas de trabajo

Este repositorio es la fuente compartida para las seis líneas de trabajo.
No crear repositorios, ramas permanentes, copias de guías ni pipelines por
cada conversación. Separar el contexto conversacional, no el sistema.

| Conversación | Documento de arranque | Responsabilidad |
|---|---|---|
| ContentFlow — AI Engineering | [ai-engineering.md](ai-engineering.md) | Arquitectura, validación, evaluación y optimización |
| ContentFlow — AInsider | [ainsider.md](ainsider.md) | Producción del canal tecnológico |
| ContentFlow — Wait Why | [wait-why.md](wait-why.md) | Producción del canal narrativo en inglés |
| ContentFlow — Cloud & Infrastructure | [cloud-infrastructure.md](cloud-infrastructure.md) | Diseño y despliegue cuando esté justificado |
| ContentFlow — Portfolio & FDE | [portfolio-fde.md](portfolio-fde.md) | Evidencias y documentación profesional |
| ContentFlow — Individual Study | [individual-study.md](individual-study.md) | Objetivos, metodología y entrega académica |

La conversación actual de AI Engineering puede titularse **ContentFlow —
Fase 4: Validación y optimización**; es la misma línea, no una séptima.

## Fuente común de estado

Antes de empezar en cualquier conversación:

1. Leer [STATUS.md](STATUS.md) y el documento de su línea.
2. Inspeccionar el estado Git y los resultados relevantes; las notas de
   estado son una fotografía fechada, no sustituyen la comprobación real.
3. Trabajar en el mismo repositorio local y preservar los archivos sin
   seguimiento y los assets originales. No sobrescribir cambios de otra
   línea. No fusionar PRs ni cambiar ramas con trabajo no guardado.
4. Si cambia un contrato, canal, resultado, decisión o dependencia, actualizar
   el documento técnico original y STATUS.md. Incluir evidencia y enlaces;
   no replicar la información en seis lugares.
5. Ejecutar comandos y comprobaciones directamente cuando los permisos lo
   permitan. No pedir al usuario que ejecute scripts rutinarios.
6. No mostrar ni publicar claves API, credenciales ni medios pesados. Mantener
   el entorno local y la aprobación humana antes de locución, corte final y
   publicación según la guía aplicable.

## Traspasos entre líneas

Registrar el cambio en STATUS.md o en la documentación técnica vinculada:
fecha, línea de origen/destino, evidencia, decisión, riesgo y siguiente paso.
Distinguir implementado, simulado, validado real y pendiente. No interpretar
un resultado sintético ni un plan válido como calidad de vídeo demostrada.

La organización de conversaciones es lógica y documental. Crear/renombrar los
chats reales requiere la interfaz de conversaciones del proyecto si no está
disponible una herramienta de gestión. No dar por creados chats que solo tengan
documentos de contexto.

## Seleccionar protocolo

Para producir un vídeo, leer [producción común](../workflows/production-common.md) y elegir [asistido](../workflows/production-assisted.md), [autónomo](../workflows/production-agentic.md) o híbrido creativo (combinación documentada en el protocolo común). Para progresar la arquitectura, seguir [desarrollo de ingeniería](../workflows/engineering-development.md). Los chats comparten repositorio y contratos; no se ha creado un segundo pipeline. No confundir el modo híbrido de producción con el despliegue híbrido nube/local.
