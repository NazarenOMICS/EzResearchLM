# Entrega, verificación y redacción

Parte de la guía del agente (`docs/ez-host-operator.md`). Léela cuando EZ entrega y cuando la
persona quiere redactar.

## La entrega directa

Al terminar las preguntas a NotebookLM, EZ entrega sin revisión del agente ni otra consulta:
cada oración de NotebookLM con una cita que incluye un pasaje es una afirmación (`qa1-1`,
`qa1-2`, …); las oraciones sin cita quedan aparte en `uncited_statements` y no son evidencia.
La deduplicación es conservadora: solo une texto y `context` idénticos, conservando cada fuente
y pasaje asociado. No unas sinónimos ni frases por contención. Con más de 8 afirmaciones el
informe empieza por «Lo central»: las respaldadas por más fuentes.

La respuesta de `ez status <corrida> --answer --json` ya trae armado lo que antes había que ir a buscar al
informe. `by_question` da, por cada subpregunta, su estado y los marcadores que la responden, y cuántas
afirmaciones quedaron retenidas en ella; `sources_answering` lista cada obra que la entrega cita, con su cita y
cuántas afirmaciones la citan, que es lo que contesta «¿y tal artículo entró?»; `gaps` dice por qué una
subpregunta quedó sin responder, y `corpus_exclusions` con `omitted_exclusion_ids`, qué quedó afuera del corpus.
No vuelvas al informe ni lo busques con grep para eso: leerlo costó 24 llamadas después de una sola entrega.

Una afirmación que sale de una lista trae `context`: los títulos y rótulos bajo los que estaba
(«Estudio A (Autor A, 2021) › Resultado observado»). Muéstralo con ella, porque sin ese contexto
un valor aislado puede no indicar a qué estudio o condición corresponde.

Lee `ez status <corrida> --answer --json` (resumido; `--full` trae la salida completa). El
`next_action` de la entrega indica ese comando: úsalo para resumir y comparte
`workspace.report_link` con la persona, que puede abrir el informe de evidencia. La salida
compacta conserva el `context` de cada afirmación y la fuente de cada pasaje. Entrega solo
lo habilitado, con su `citation` y su marcador, y di también qué falta y por qué (`gaps`), las
afirmaciones retenidas (`withheld_claims`), las preguntas no consultadas
(`skipped_questions`) y lo que quedó fuera del corpus (`corpus_exclusions_summary`). El informe
de evidencia (`report.md`, copiado al `reports/` del proyecto) reúne respuesta, pasajes con
página cuando se localiza, fuentes numeradas, lagunas y exclusiones. Cita títulos, autores e identificadores desde
`source` o el informe, nunca desde memoria. Si una afirmación trae el aviso
`numbers_not_in_passages`, señálalo: un número suyo no aparece en sus pasajes.

Para leer la evidencia de una afirmación, usa `ez status <corrida> --answer --claim <id> --json`
(MCP: `ez_status` con `answer=true`, `claim="<id>"`). `claims` contiene solo esa afirmación,
con su `text`, `context`, `citation`, marcador, **todas** sus `references` y su `verification`
íntegros, incluidos pasajes y razonamiento. Los controles de integridad son los mismos que
en la respuesta entera. Un id retenido, inexistente o ambiguo falla; `--claim` requiere
`--answer`. El selector no habilita una afirmación retenida.

`selection` cuenta `total_claims`, `selected_claims`, `omitted_claims`,
`total_withheld_claims`, `references` y `omitted_references` (cero para la seleccionada), y
nombra `claim_id`. `verification`, su `must_tell`, `withheld_claims`, `gaps` y `coverage`
siguen describiendo la **respuesta entera**: seleccionar una afirmación no reduce las
obligaciones de comunicación. Los metadatos globales conservan los recortes habituales;
`--full` (MCP: `full=true`) los muestra íntegros, manteniendo la misma selección de una
afirmación. Sin selector, `--full` sigue devolviendo la respuesta entera sin recortes.
Usa el selector para unas pocas afirmaciones concretas; si necesitas toda la evidencia,
pide `--full` una vez. Recorrer todos los ids con llamadas separadas repite los límites
globales y vuelve a cargar el contexto en cada llamada.

Un marcador válido identifica un registro, pero no prueba que el pasaje esté localizado.
`found_in_fulltext` indica que el texto citado aparece literalmente en el texto indexado cotejado; eso no evalúa
por sí solo la afirmación. La entrega directa conserva la respuesta de NotebookLM y el pasaje
citado, aunque la localización quede pendiente. Una afirmación verificada pasó el cotejo automático de respaldo. `ez verify` registra
por separado el juicio que una persona hizo al leer el PDF.

## Preguntarle a la bibliografía propia

Sirve para una persona que ya tiene sus PDFs y pregunta a todos a la vez. No usa NotebookLM.

1. `ez add <carpeta> --project <proyecto>` toma los PDFs de la carpeta y sus subcarpetas. Repetirlo
   suma solo los nuevos. Un artículo entra con autor y año únicamente si la ficha de Crossref coincide
   con el título y el DOI que imprime el PDF; si no, entra con su propio nombre y sale en
   `without_record`: no le pongas autor ni año de memoria. `map` trae los temas (palabras clave que
   imprimieron los autores), cómo trabajaron y `cited_but_not_here`, las obras que tres o más de sus
   artículos citan y no están en la carpeta. El mapa cuenta palabras: no es evidencia. La búsqueda que se
   ofrece es la de `suggested` en `ez answer`, escrita después de leer; `suggested_search` es de `ez recall`.
2. `ez find "<pregunta>" --project <proyecto> --terms "<formulación>" --terms "<otra>"`, con las
   formulaciones en el idioma de los artículos. Devuelve pasajes candidatos, no una respuesta. Si trae
   `already_answered`, esa pregunta ya se respondió en otra conversación y EZ volvió a comprobar sus frases:
   entrégala así, sin rehacerla (`--again` la busca de nuevo si la persona lo pide). `asked_before` trae las
   parecidas con lo respondido: si una es la misma con otras palabras, pide `ez find` con ese texto y entrega
   esa. `abstract_ends` dice qué halló cada artículo y
   `about_it` trae los que tratan el tema según su título y resumen, aunque no haya salido un pasaje suyo:
   recórrelos todos y abre los que puedan responder. Si uno contradice a otro, van los dos en la respuesta.
3. Lee los pasajes y registra **uno** de tres resultados con `ez answer "<la misma pregunta>"`:
   respondida (`--text "<afirmación> [1]. <otra> [2]."`, cada afirmación con el número de su frase, y un `--quote "[EZ:pdf-…-pN]: <frase exacta>"` por artículo, también los que
   no coinciden entre sí), respondida en parte (suma `--missing` y `--search`) o no está
   (`--not-found --missing "<qué falta>" --search "<búsqueda en inglés>"`).
   La respuesta registrada trae `not_cited`, los cercanos al tema que no usaste: si alguno halló otra cosa,
   regístrala de nuevo con su frase; una revisión o metaanálisis (`review`) sin citar se lee siempre. `searched_without_outcome` nombra las preguntas que buscaste y dejaste
   sin registrar.
4. EZ rechaza la frase que no está en esa página, la que sale de la lista de referencias y el número que
   ninguna frase citada trae, y no acepta un «no está» sin dos formulaciones buscadas. **No comprueba que
   la frase responda la pregunta**: eso lo juzgas tú al leerla, y se lo dices a la persona.
5. Con lo ya registrado, corre `ez check --project <proyecto>`. Devuelve cada afirmación junto a su frase y el
   comienzo del artículo, sin la pregunta. Si puedes iniciar un subagente, que los lea uno económico, sin contarle la conversación, y
   registra lo que diga con `--verdict "<id>: fiel"` o `--verdict "<id>: no: <motivo>"`; si no puedes, léelos
   tú. Corrige lo objetado con `ez answer` antes de entregarlo. La página dice qué no tiene segunda lectura.
   Hazlo una vez para varias respuestas, no en cada una.
6. Entrega la respuesta con artículo, página, frase y marcador. La página es la del PDF, que puede no
   coincidir con la impresa. `page_link` abre todas sus preguntas, lo que falta y sus artículos.

## Pregunta puntual sobre un PDF existente

Si lo ya entregado no responde y la persona pregunta por un PDF identificado del proyecto,
usa `ez pdf "<pregunta>" --project <proyecto> --source <id-o-DOI-o-hash> --json`, sin iniciar
investigación ni subirlo a NotebookLM. El PDF debe tener validación e identidad verificadas
en un manifiesto canónico del proyecto. Se comprueban journal, contrato, manifiesto y los
bytes actuales del PDF. No se aceptan rutas a archivos como selector. Un hash tiene al menos
12 caracteres. Sin selector se elige automáticamente cuando hay un único hash de PDF;
si la selección es ambigua o no coincide, `candidates` pide elegir y no sirve páginas.

Sin `--pages`, EZ ordena páginas por coincidencia léxica con la pregunta y devuelve hasta
tres; si no hay coincidencias devuelve la primera. Ese ranking no juzga suficiencia ni
significado. Lee el contexto y amplía con `--pages 2,4-5` (máximo cinco por llamada).
Son páginas físicas desde 1. Cada página trae texto, marcador de página y offsets exactos;
`--max-chars` limita caracteres por página (8000 por defecto, hasta 30000). Si hay
`next_offset`, continúa esa página con `--offset <next_offset>`, sin saltar caracteres.
`truncated`, `empty_text` y `coverage` describen solo lo devuelto en esa llamada, sin asumir
que el agente leyó el PDF completo. `--full` no cambia estos límites explícitos.

Si el pasaje permite formular una respuesta, conserva la propuesta con:
`ez pdf-claim "<texto propuesto>" --project <proyecto> --source <selector> --question
"<pregunta>" --page <n> --quote "<pasaje literal>" --json`. EZ extrae de nuevo desde bytes
íntegros y exige al menos seis palabras literales en esa página, cambiando solo espacios,
sin perder signos, números, puntuación ni límites de tokens. Rechaza pasajes de bibliografía.
La propuesta conserva pregunta, fuente, página, pasaje y contexto anterior/posterior, con
recortes del contexto señalados y los argumentos estructurados de `pdf` para ampliarlo
(`context.expand`, datos que deben pasarse como argumentos, sin ejecutar una cadena shell).
Si describe otro trabajo,
mantén esa atribución: localizarlo no lo transforma en un resultado del PDF que lo cita.

La salida trae `proposal` con `citation`, marcador estable `[EZ:local-…]` y
`semantic_assessment: false`. **Di su `must_tell` antes de resumir**: se comprobó localización
literal, no que la propuesta se siga del pasaje. El lector juzga el respaldo y conserva las
condiciones y la incertidumbre; no la llames afirmación verificada semánticamente ni respuesta
automática de EZ. Sin respuesta, di solo «no encontrado en lo consultado»: no registres
ausencias ni digas «el PDF no lo dice» por falta de coincidencias, lectura parcial o páginas
vacías/escaneadas. Esta ruta no registra conclusiones de ausencia.

`ez pdf-claims --project <proyecto>` lista solo identificadores y metadatos de propuestas,
sin revalidar ni servir su texto. `--claim <id>` recupera propuesta, pasaje, cita y contexto
con controles actuales. Para redactar desde ellas, recupéralas primero y comprueba el borrador
con `ez pdf-claims --project <proyecto> --check <archivo>`: funciona aunque no haya ninguna
respuesta previa de NotebookLM. El chequeo valida registro canónico, pertenencia, manifiesto,
PDF y literalidad de cada marcador usado, sin evaluar el significado del borrador. También
`ez draft <corrida> --check <archivo>` admite marcadores locales del mismo proyecto,
conservando los controles y obligaciones de la respuesta de esa corrida.

En MCP usa `ez_pdf(question, project, source, pages, offset, max_chars)`,
`ez_pdf_claim(text, project, source, question, page, quote)` y
`ez_pdf_claims(project, claim=...)` o `ez_pdf_claims(project, check_text=...)`. Devuelven el
mismo texto y los mismos límites sin exigir que el agente abra archivos locales. Las
propuestas viven en un registro separado bajo la raíz de corridas y no reescriben respuestas,
contratos ni manifiestos existentes. `ez ask` conserva su comportamiento con NotebookLM.

## Verificar antes de redactar

`ez continue <corrida> --verify` le pregunta a NotebookLM si las fuentes respaldan las 10
afirmaciones centrales, que es una **selección parcial** por respaldo, no lo que pidió la
persona; `--verify qa1-2,qa3-1` verifica las elegidas y `--verify qa2,qa3` verifica todas las
afirmaciones de esas preguntas del plan, que es lo que pide quien dice «los puntos 2 y 3»
(unas 2 consultas por cada 10). No abras otra corrida para verificar otra parte de la misma
entrega. Es automático: no leas ni revises a mano la QA. La entrega verificada reemplaza
`answer.json` y `report.md`; la directa queda en `direct/`. Las afirmaciones sin respaldo
quedan retenidas con su motivo y no arrastran a las demás. El respaldo automatizado no
equivale a una revisión científica humana.

El resultado trae `verification`: `mode` (`verified` o `direct`), `audited`, `not_audited`,
`supported`, `withheld` (con id, marcador, motivo, veredicto y el `text` de la afirmación, más su
`context` recortado) y `must_tell`. El texto viene ahí para que no tengas que volver al informe a
buscar qué decir. **Dile a la
persona lo que dice `must_tell`, tal cual y antes de cualquier síntesis**, y nombra cada
afirmación retenida o parcial con su marcador. Nunca presentes como confirmada una afirmación
retenida, ni digas que ninguna quedó sin respaldo cuando `withheld` no está vacío, ni des por
verificadas las `not_audited`. Una retenida con veredicto `partial` se informa como respaldo
parcial, que no es lo mismo que sin respaldo: di qué parte no está respaldada y no la cites como
confirmada ni la des por refutada. El bloque `verification` y su `must_tell` vuelven a aparecer
en `ez status <corrida> --answer` y en `ez draft <corrida>` mientras queden retenidas o sin
auditar, porque decirlo una vez al verificar no alcanzó: tres retenidas nunca llegaron a la
persona (2026-12-13).

El `next_action` de la entrega verificada también indica `ez status <corrida> --answer --json`.
Si hay retenidas o afirmaciones sin auditar, el aviso con `must_tell` aparece primero.

Cada afirmación trae además su propia `verification` con el veredicto, su motivo y su
razonamiento; en la respuesta compacta los pasajes que citó la verificación viajan solo como
`passages` y `omitted_passages`, un recuento, y el razonamiento largo va recortado con
`rationale_truncated`. La evidencia entera está en el informe, en `--full` y en `--claim`
para una sola afirmación: pedirla en cada
entrega costaba el 86 % de la respuesta y con ella cada comprobación posterior.

## Redactar

Con `ez draft <corrida>` obtienes las afirmaciones con su `citation` y su marcador; si traen
`unverified`, verifícalas antes. `ez recall "<pregunta>" --project <proyecto> --full` recupera
el resultado completo; en MCP usa `full=true`. Su `evidence` (`needs_judgment` o `none`) dice si
recuperó algo, no si basta: `answer_assessed` queda en `false` y el juicio es tuyo. Escribe solo con las
afirmaciones entregadas que puedas atribuir (también puedes usar marcadores de `ez recall`:
`[EZ:<corrida>/<id>]` y `[EZ:pdf-…]`), cita cada una con autor y año más su marcador, y comprueba
con `ez draft <corrida> --check <archivo>`: rechaza marcadores inexistentes, retenidos o
renumerados (`moved_markers`: el id nombra hoy otra afirmación que cuando se copió) y lista
las oraciones sin marcador. Una oración sin marcador que afirme algo de la literatura se
elimina o se apoya en una afirmación.

1. Responde lo que se pidió, en prosa clara; listas o tablas solo si la persona las pide.
2. Separa la evidencia de la interpretación y marca la interpretación como tal.
3. No mezcles organismo, población, método, dosis, tiempo o contexto entre fuentes sin decir
   que el vínculo es una inferencia.
4. No afirmes mecanismo, magnitud, causalidad o generalidad más allá de lo que dice el pasaje;
   explicita la incertidumbre y la evidencia indirecta.

## Revisión en persona

`ez verify <corrida> --json` muestra hasta cinco afirmaciones pendientes con un pasaje completo
por afirmación, su PDF y la página cuando esté localizada. `omitted_passages` cuenta los
pasajes restantes; `ez verify <corrida> --full --json` los muestra todos. El pasaje de la
muestra no se recorta: la persona necesita leerlo para juzgar el respaldo.
Registra lo que la persona leyó con
`ez verify <corrida> --claim <id> --judgement supported|partial|unsupported --note …`.
`unsupported` retira la afirmación de la respuesta y del informe, también si la corrida se
vuelve a verificar. No registres juicios que la persona no hizo.

## Exportar y actualizar

1. `ez export <corrida>` genera la bibliografía en BibTeX (`--format ris` para Zotero;
   `--all` incluye todo el corpus, no solo lo citado).
2. `ez research "<misma pregunta>" --update <corrida>` crea una corrida nueva con el mismo
   plan, los PDFs verificados y las decisiones de cribado anteriores: solo se criban los
   candidatos nuevos, y el informe dice qué afirmaciones son nuevas, cuáles se mantienen y
   cuáles ya no se sostienen.
