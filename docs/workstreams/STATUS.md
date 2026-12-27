# Estado compartido — 2026-12-24

## Repositorio y ramas

- Repo: adelrioj01/ContentFlow.
- Checkout local: wait-why-integration (directorio dentro de ContentFlowX).
- PR #2: fases 1–3, feat/contentflow-foundations-v1 → main; abierto, borrador.
- PR #3: fase 4, feat/contentflow-phase4-validation → feat/wait-why-channel-v1;
  abierto, borrador. Integra los cambios técnicos posteriores a la migración.
- Los cambios anteriores se subieron mediante el conector de GitHub;
  no asumir que la rama activa local contiene los mismos commits. Conservar los
  cambios locales y los episodios no rastreados. No fusionar automáticamente.

## Fases y evidencia

- Fases 1–3: arquitectura modular, LangGraph, checkpoints, request ledger,
  benchmark A/B, evaluaciones offline y observabilidad; implementadas.
- Fase 4: en curso. OpenAI y ElevenLabs responden desde la ejecución local
  autorizada; presencia y autenticación de metadatos comprobadas. La
  generación de voz y el render completo se validaron en piloto asistido 004;
  no en el camino autónomo.
- 102 tests offline superados con FFmpeg/ffprobe disponibles después del
  cambio de vinculación de assets y render alternativo. El uso de clientes
  simulados no constituye prueba de calidad.
- Tres pilotos reales emparejados y una recuperación visual separada:
  ver [documentación de fase 4](../phase4-real-validation.md).
  Coste estimado de los tres primeros pilotos USD 0.23399475 (tarifa de lista, no factura).
  Tercer piloto: baseline válido estructuralmente pero guion de 47 palabras
  para 65 s; guion multiagente 88/100, visual rechazado.
  Recuperación visual: ambas estructuras válidas, 78/100 en ambas críticas.
  No hay una comparación ciega completada; el montaje asistido posterior se documenta abajo.
- Resultado de recuperación: [informe](../phase4-visual-recovery-003.md).
  Candidato local separado en out/human-review/pilot-003-visual-recovery;
  preservado como evidencia de recuperación. No presentar resultado como éxito autónomo.
- Piloto 004 asistido: guion revisado aprobado, corte visual silencioso de 60 s
  renderizado, decodificado y aprobado; locución ElevenLabs directa y vídeo
  final privado de 59.1 s verificados técnicamente. Ver [informe final](../phase4-final-pilot-004.md).
  Ver [informe](../phase4-visual-pilot-004.md).
- Piloto 006: vinculación automática y dos MP4 silenciosos reales, 65.0 y
  63.4 s, ambos con gate técnico aprobado; el rechazo creativo original del
  brazo multiagente sigue vigente. Sin nuevas llamadas de pago. Ver
  [informe](../phase4-visual-binding-006.md). Pendientes calidad editorial
  independiente y camino v3 en vivo con voz aprobada.
- Fases 5–9: MCP, RAG, cloud, productización y portfolio pendiente de desarrollo
  progresivo; no contratar infraestructura antes de la validación real.

## Siguiente decisión

No repetir el A/B pagado sin cambio sustantivo. Ya implementada la vinculación
estructurada de recursos visuales y preflight de composición/render en el
[piloto 006](../phase4-visual-binding-006.md). Preservar la evidencia negativa;
corregir defectos de composición y obtener revisión independiente de cortes
con el mismo inventario/renderer. Probar routing en una muestra
mayor de ranking antes de activar la configuración experimental; caché apagada
en comparaciones. Revisar cargo ElevenLabs. Mantener el vídeo privado.

## Canales

- AInsider: perfil y guía en channels/ainsider.json y channels/ainsider.md.
  Voz independiente pendiente de configuración/validación.
- Wait Why: perfil y guía en channels/wait-why.json y channels/wait-why.md.
  Personajes/poses/assets originales en el archivo local mi-canal, catalogados
  en channels/wait-why.assets.json. Primer episodio inglés previo ya producido
  mediante el flujo asistido; no confundirlo con render validado de la fase 4.

## Registro de traspasos

| Fecha | Línea | Cambio | Próximo paso |
|---|---|---|---|
| 2026-12-24 | AI Engineering → Wait Why | Piloto visual bloqueado; candidato separado para revisión | Revisar guion y visual antes de voz |
| 2026-12-24 | AI Engineering → Portfolio/FDE/Individual Study | Evidencia de pilotos y fallos documentados | Usarla con sus limitaciones; no inventar benchmarks |
| 2026-12-24 | Todas | Organización en seis líneas con un único repo y estado compartido | Leer el contexto de la línea antes de comenzar |

| 2026-12-24 | Wait Why | Guion aprobado; corte visual 004 renderizado | Aprobación visual antes de voz |
| 2026-12-24 | Wait Why | Voz API y render final privado verificados | Revisión editorial; no publicar |
| 2026-12-24 | AI Engineering | Presupuesto estimado, cache, A/B 005 y replay rank real | Asset binding y evaluación controlada |
| 2026-12-24 | AI Engineering | Asset binding determinista, contratos y plantillas; piloto 006 | Revisión visual y nueva validación v3 acotada |

## Actualización 2026-12-25 — trabajo paralelo
- Fase 4: muestra silenciosa stage-v2 de 24,5 s validada técnicamente; comparación completa stage-v2 y suite global bloqueadas por salida HTTPS inesperada de telemetría. No se repitieron. 80 ejecuciones sintéticas de ambos canales pasaron contratos. Informe de coste histórico estimado de 37 llamadas: USD 0,31762720, no factura ni coste total de producción. Revisión humana y benchmark completo pendientes.
- Fase 5: MCP local allowlist, cliente/servidor stdio y descubrimiento verificados; sin herramientas externas activadas.
- Fase 6: recuperación BM25 por canal y planning opt-in; dev local 27/27 y portable 21/21, challenge local 6/10 y portable 4/8, sin LLM real.
- Fase 7: especificación Docker planning-only, daemon no disponible, sin despliegue cloud.
- Fase 8: consulta operativa local por canal, sin autenticación multiusuario ni dashboard.
- Fase 9: arquitectura/ADRs, caso de estudio y metodología académica redactados con limitaciones explícitas.
- Sin nuevos gastos API, publicación ni contratación de infraestructura. Ver README para enlaces.

## Actualización 2026-12-25 - auditoría AI Engineering
- PR #3 abierto en borrador, head auditado `ab52bb4517bced0294d774f70c59d2ed46629a42`. Checkout local permanece en `feat/wait-why-channel-v1` (`6920fc9`) con cambios sin guardar en Git; preservar episodios y no cambiar de rama.
- CI remota verificada: [run 51859691037](https://github.com/adelrioj01/ContentFlow/actions/runs/51859691037), 188 tests ejecutados, 187 aprobados y 1 omitido (compatibilidad TEMP de Windows), benchmarks sintéticos y TypeScript aprobados. No equivale a suite local Windows ni a prueba de producción.
- Fase 4: inspección confirmó 746 fotogramas parciales del baseline stage-v2, sin MP4 final ni segundo brazo. Origen de la conexión HTTPS aún no atribuido; no repetir comandos bloqueados ni modificar controles. Nuevo checkpoint de estado del par y minimización de credenciales para subprocesos multimedia; 3 tests nuevos locales con procesos simulados aprobados. Ver [auditoría y límites](../phase4-real-validation.md#2026-12-25-independent-ci-verification-and-interrupted-render-hardening).
- Configuración presente (solo presencia): OpenAI key/model, ElevenLabs key y voz Wait Why; falta voz específica AInsider. Saldo real no comprobado; sin gasto nuevo.
- Próximo paso: atribución/autorización del render local y evaluación editorial ciega del par stage-v1 ya existente. Preparar nuevos briefs de ambos canales sin gasto ni publicación hasta completar los gates. Mantener el PR en borrador.

## 2026-12-25 — Protocolos de trabajo versionados

- [Producción común](../workflows/production-common.md), [asistida](../workflows/production-assisted.md), [autónoma](../workflows/production-agentic.md) y [desarrollo de ingeniería](../workflows/engineering-development.md).
- El modo híbrido creativo combina etapas y registra handoffs, sin crear otro pipeline. No implica migrar a la nube. Las vías asistida y autónoma comparten contratos, recursos, gates y estado; el flujo autónomo sigue en validación.
- Cambio exclusivamente documental: no activa APIs, no modifica el renderer ni autoriza gastos, publicaciones o nuevos despliegues. Mantener el modo y los hitos ya acordados para los episodios en curso.

## 2026-12-25 - Benchmark de tres brazos y diagnóstico RAG

- CI del head anterior `e0a8121e6ee0d24b09d82a3ca2fd899110a6ca4d`: [run 51861484864](https://github.com/adelrioj01/ContentFlow/actions/runs/51861484864), 191 tests ejecutados, 190 aprobados y 1 omitido (Windows TEMP); benchmarks sintéticos y TypeScript aprobados.
- Fase 4: nuevo modo opcional de comparación de tres brazos estrictamente simulado (directo, multiagente y multiagente con etiqueta alternativa solo para ranking). 120/120 planes sintéticos superaron contratos en 40 casos existentes de ambos canales, 520 entradas de ledger verificadas con 40 rank alternativos y 0 discrepancias. No hay evidencia de calidad/ahorro/modelos reales. Dos tests nuevos aprobados. Ver [benchmark](../evaluation-and-observability.md#2026-12-25-three-arm-routing-wiring-benchmark).
- Fase 6: diagnóstico de ranking BM25 por profundidad y canal: challenge portable 4/8 a k=5, 5/8 a k=10 y k=20; AInsider 0/2 incluso a k=20. Dev portable 21/21 conserva regresión. Dos tests nuevos aprobados. No se cambió el ranking ni su default; ver [diagnóstico](../phase6-knowledge-foundations.md#2026-12-25-ranking-depth-diagnostics).
- Sin gasto, render, cambio de assets o publicación. Render stage-v2 y telemetría pendientes de atribución autorizada; revisión editorial independiente todavía pendiente. Siguiente trabajo offline: nuevos casos de evaluación independiente y contrato de revisión de tres candidatos; no activar routing real hasta ampliar el replay y verificar presupuesto.

## 2026-12-25 - Revisión de tres candidatos y expansión léxica RAG

- CI de `bc5271ffa35fe9bd5330d920cce3206db6087563`: [run 51862298110](https://github.com/adelrioj01/ContentFlow/actions/runs/51862298110), 195 tests ejecutados, 194 aprobados y 1 omitido (Windows TEMP). Benchmarks sintéticos y TypeScript aprobados.
- Fase 4: contrato de revisión de cortes silenciosos ampliado a tres brazos exactos, con hashes, mismo brief/inventario, revisión ciega y triples completos; rechaza fuentes simuladas. Ocho tests (seis anteriores y dos nuevos) aprobados. Paquete real stage-v1 anterior sigue verificable: 0 pares de ratings reales, sin aprobación inventada. No existe tercer corte real; ver [contrato](../phase4-evaluation-hardening-007.md#2026-12-25-three-candidate-silent-cut-review-contract).
- Fase 6: perfil experimental léxico bilingüe opt-in de evaluación, sin cambiar el default de producción. Dev portable 21/21 ambos; challenge conocido 4/8 -> 7/8, recall 56,25% -> 87,5%; nueva transferencia de 10 consultas (autoría de desarrollo, no independiente) 9/10 ambos, negativos aprobados. 29 tests focalizados de conocimiento aprobados. Ver [ablación](../phase6-knowledge-foundations.md#2026-12-25-explicit-experimental-lexical-expansion). No activar perfil por defecto sin evidencia independiente.
- Sin gastos, renders nuevos, cambios de assets ni publicación. Pendientes: evaluación editorial independiente, atribución autorizada del egress y comparación real con presupuesto verificado. Mantener el PR en borrador.

## 2026-12-25 - Render egress recovery and frame consistency

- Security HOLD remains active: 746 partial frames, no final MP4; origin of reported HTTPS telemetry not attributable from accessible evidence. Cached renderer/browser verified locally; no blocked commands retried or controls changed.
- [Recovery runbook](../render-egress-recovery.md) defines required security-owner disposition, approved synthetic diagnostic and separately authorized production render. No approval granted in the current environment. Incident packet is local-only and ignored.
- Fixed Python/Remotion half-frame rounding agreement; four focused mock-based safety tests passed. Current Wait Why silent-cut handoff verified offline, with frozen inputs and assets; actual render remains held. No private inputs or artifacts uploaded, no API spend or publication.
- Next: obtain redacted incident metadata and scoped authorization through the security-policy owner before starting the renderer; preserve the production handoff and require visual approval before voice.

## 2026-12-25 - Render recovery follow-up

- CI of `6035b6e62340b333772f07d0c7b38dafd7d100dc` succeeded ([run 51864935289](https://github.com/adelrioj01/ContentFlow/actions/runs/51864935289)): 202 tests run, 201 passed, one skipped; Python benchmarks and TypeScript checks passed. This is offline Ubuntu CI, not authorization or Windows rendering evidence.
- Official platform support route verified: https://help.openai.com/es-es/articles/6614161-how-can-i-contact-support . Original policy alert/decision ID still unavailable; no case submitted, no private data transmitted, no render attempted. Security owner review remains required; no policy changes.

## 2026-12-26 - Recovered later telemetry rejection

- User recovered the literal subsequent integrated-test auto-review rejection: HTTPS to `dc.services.visualstudio.com`, unknown payload and no explicit egress consent. Initial render alert remains incomplete; the later session ID is not a security incident ID. Microsoft documents the destination as Application Insights telemetry. No process or transmission result established.
- Read-only dependency search: 20,110 text source/configuration files inspected, no matching hostname or Application Insights SDK string; native binaries, dynamic code and host processes are not excluded by this evidence. No network probe, render, blocked-suite retry or policy change.
- [Runbook update](../render-egress-recovery.md): retain HOLD and request owner disposition plus diagnostic scope with no external data transfer. Episode remains prepared; no new spend or publication.

## 2026-12-26 - Native telemetry inspection and synthetic diagnostic preparation

- 89 native binaries inspected read-only, with separate checks of FFmpeg, ffprobe and Chrome. No exact telemetry destination found; one package-name string in Bun is not process attribution. Application log metadata query denied. No network probe or blocked command repeated.
- Frozen local synthetic diagnostic props: 5 s, 150 frames, no private assets or audio; schema and frame count passed offline. The diagnostic has not run and is held pending official security disposition. See [runbook](../render-egress-recovery.md). No expense, policy changes or publication.

## 2026-12-26 - Feedback metadata prepared
- Current conversation thread/session ID recovered and stored only in ignored local feedback metadata, not attributed to the original blocked render. Later subprocess session 20372 is separately identified; original session and security decision IDs unavailable. Windows build 26300.10251 verified; desktop app version and actual Windows sandbox backend unverified. CODEX_HOME unset; default sandbox.log not found. No logs shared, feedback submitted, controls changed or blocked execution repeated.


## 2026-12-27 - AI Engineering y ContentFlow Studio

- **Fase 4:** la revisión ciega de planes ahora informa cobertura y diferencia pareada con igual peso por brief. La comparación reproducible de tres brazos pasó 120/120 contratos simulados (36 casos AInsider y 4 Wait Why, tres brazos por caso). Las solicitudes son del proveedor simulado y las latencias son locales. No hay nuevas valoraciones editoriales ni resultados de APIs reales. Ver [evaluación](../evaluation-and-observability.md).
- **Fase 5:** el resumen de auditoría MCP por canal informa llamadas registradas, terminales, incompletas y latencia. El smoke local stdio de Wait Why registró dos resultados correctos y cero incompletos. El coste del proveedor queda desconocido. ElevenLabs en vivo, vidIQ y selección autónoma siguen pendientes. Ver [contratos MCP](../phase5-mcp-foundations.md).
- **Fase 6:** 12 casos operativos congelados, redactados por el equipo de desarrollo. Ambos perfiles dieron 10/12, precisión etiquetada a k=5 de 0,16, recall y MRR de 0,80, y dos controles negativos correctos. Se conserva BM25 por defecto. Ver [RAG y protocolo de ablación](../phase6-knowledge-foundations.md).
- **Fase 7:** se corrigió el contexto Docker de planificación para incluir la guía y las instrucciones de los roles. En un árbol aislado se cargaron el prompt directo y los seis roles de LangGraph. `pip check` pasó. El daemon Docker local sigue inaccesible y el build queda pendiente. Ver [portabilidad](../phase7-local-portability.md).
- **Fases 8–9:** [Studio](../phase8-local-operations.md) expone por loopback la consulta operativa existente y un resumen MCP opcional. Prueba HTTP con los datos locales de trabajo, Wait Why 4 registros y AInsider 0. Se actualizaron el [ADR](../architecture-and-decisions.md), la [demo profesional](../portfolio-case-study.md) y la [metodología de estudio](../individual-study-methodology.md).
- **Verificación:** 90 pruebas focalizadas en Windows sobre un checkout aislado desde `99adb57`. La suite multimedia local permanece bajo el bloqueo existente. Cero llamadas de pago, gasto adicional USD 0, cero renderizados nuevos y cero despliegues. Próximos hitos: revisión editorial independiente, comparación real con presupuesto verificado y resolución autorizada del bloqueo antes de retomar el render.
