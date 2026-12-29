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

## Qué se puede afirmar, y con qué estudios

NotebookLM da el panorama, no la respuesta: le pone una cita a una oración cuando la fuente habla de eso. Para una
tesis no alcanza; y si NotebookLM falla o pide entrar de nuevo, `ez support <corrida>` responde igual, con los artículos que ya
están (`without_notebooklm`): ofrécele eso o reintentar. Una introducción que repite lo que midieron otros no es el estudio que hay que citar, y un artículo
que nombra el tema al pasar no respalda nada. Por eso, **antes de responderle a la persona**:

1. Lee la entrega (`ez status <corrida> --answer --json`) y corre `ez support <corrida> --json`. Te dice en qué archivo
   escribir (`write_to`) y qué afirmaciones ya tiene guardadas el proyecto (`saved_in_project`).
2. Escribe ahí entre 4 y 8 afirmaciones, las que responden la pregunta, una por línea:

   `<afirmación> | <búsqueda>; <otra búsqueda> | <ids de la entrega de donde sale>`

   Una sola idea en cada una, con su condición, como iría en la tesis: algo que un artículo pudo haber hallado o
   refutado, y en el idioma de la persona. «Algunos estudios señalan…» no sirve. Si hay dos posturas, escribe una: la lectura dirá quién halló lo
   contrario. Las búsquedas van en el idioma de los artículos. Si una guardada ya lo dice, pon su id en vez del texto.
3. `ez support <corrida> --say <archivo> --json` busca cada afirmación en **todos** los artículos del proyecto, no solo en
   los que citó NotebookLM, y arma en `sheets` lo que hay que leer. Dale cada archivo a un subagente económico, todos a la
   vez, con la frase de `next_action` y nada más: no le cuentes la pregunta ni lo que esperas. No los leas tú.
4. `ez support <corrida> --reader "<quién leyó>" --json`. EZ comprueba que cada frase esté en su página y que un hallazgo
   no salga de una oración que cita a otro trabajo; lo que no pasa vuelve en `rejected` y se lee de nuevo. Una frase copiada con
   un guion de menos o de la página vecina la corrige EZ con el texto de la página.
5. Trae otra vez `sheets`: lo que un solo lector dio como hallazgo, a favor o en contra, lo confirma otro antes de citarlo. Dáselas
   a subagentes nuevos de un modelo intermedio, no al que leyó ni al más económico: son pocas y deciden qué se cita. De los que quedaron
   en contra dice además si les salió al revés o si no hallaron ese efecto: en una tesis no es lo mismo. Para decir que sí tiene que escribir cómo
   salió ese resultado (sorteo, medición, encuesta o cálculo), qué se midió y en quién; un «sí» solo vuelve en `rejected`. Lo que se había confirmado
   sin decirlo se pregunta otra vez, una sola. Con ellas pueden venir hojas `estudios-…`,
   que preguntan una sola vez por artículo qué clase de estudio es: esas las puede leer el modelo más económico. Repite el paso 4. Mientras haya `sheets`, falta leer.
6. Escribe la respuesta con `statements`, cada una según su `state`:

| `state` | Qué quiere decir | Qué haces |
|---|---|---|
| `supported` | Al menos un artículo lo halló | Afírmala y cita a los de `found`, con su página |
| `disputed` | Unos lo hallaron, entero o en parte, y otros no | Di las dos cosas, cada una con los suyos, y separa a los que hallaron lo contrario (`contradicts`) de los que no hallaron ese efecto (`no_effect`) |
| `partial` | Lo hallaron con menos alcance | Escríbela con el alcance que dice `reason` |
| `second_hand` | Solo lo dicen artículos que lo toman de otro | Cita al original (`who`), o «citado en» |
| `contradicted` | Los artículos no lo hallaron, o hallaron lo contrario | No la afirmes; di cuál de las dos cosas |
| `unsure` | El lector no pudo decidir | No la uses sin que la persona lea el pasaje |
| `mentioned_only` | Hablan del tema y no lo dicen | No la uses |
| `absent` | Ningún artículo habla de eso | No la uses; ofrece buscar artículos |

**No decidas por cuántos.** Siete encuestas y un experimento no se suman: cada estudio trae en `study` qué hicieron sus autores (experimento al azar, comparación sin sorteo,
encuesta, revisión…), a quiénes y si lo midieron o es lo que responden las personas, y van primero los que más prueban. `by_study` da la cuenta de cada lado, y
`caution`, lo que esos estudios no permiten decir: cúmplelo al escribir. La clase es del artículo; si un resultado no salió así (una fase sin sortear, una
encuesta dentro de un ensayo), lo dice `here` y vale más. EZ no pone nota ni mira la revista; cuánto vale cada clase en su campo lo decide la
persona, así que dile de qué clase es cada uno. «A cuántos, sin confirmar» quiere decir que el lector no lo pudo mostrar, no que el artículo no lo diga.

Los de `mentions` no se citan aunque NotebookLM los haya puesto; `cites_against` son los que cuentan que otro halló lo contrario. Di que lo leyó un lector automático, no una persona. Para
corregir la lista, edita el archivo y repite desde el paso 3: lo ya leído no se lee otra vez.

Las afirmaciones quedan en el proyecto, no en la corrida. Si la persona vuelve otro día con algo parecido, `ez recall` las trae
en `statements`: responde con esas y con los mismos estudios.

**Cuando entran artículos nuevos**, por una investigación o con `ez add`, se comparan con todo lo que ya estaba afirmado.
`ez support <corrida>` los suma a la lectura de lo nuevo; sin corrida, `ez support --project <proyecto>` lee solo eso. Mientras falte,
`ez recall` lo dice en `articles_not_compared`: hazlo antes de responder. Lo que cambie viene en `changes`, con lo que valía
(`was`), lo que vale (`now`) y la frase del artículo. Si ese artículo ya estaba y se volvió a leer trae `before`, lo que se le había anotado; sin
artículos trae `why`. No digas que hubo estudios nuevos si no los hubo. **Dilo antes que nada**: la persona puede haberlo escrito en su tesis como estaba. Si es un
estudio en contra, lee primero esa página con `ez pdf` y confirma que hable de las mismas condiciones; si no, corrige el juicio
como dice `next_action`. El cambio queda fechado en la afirmación y en los informes de los otros días que la usan, salvo los que la
persona haya editado (`reports_edited_by_hand`). Si cambia el juicio de un estudio que ya está citado en un párrafo, viene en
`paragraphs_to_redo` con lo que se decía de él y lo que se dice ahora: avísale, porque puede estar en su tesis.

El informe las muestra al comienzo y `ez draft` las da como material para redactar. También sirve sin investigación, con los
PDFs que cargó la persona: `ez support --project <proyecto>`. En MCP: `ez_support`, con las líneas en `statements` y `verdicts`.

## Preguntarle a la bibliografía propia

Tiene su propia guía, de una página: `docs/agent/pdfs-propios.md`. Para ese uso no hace falta leer nada más.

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

## Preguntarle a NotebookLM si se sostiene (`--verify`)

`ez continue <corrida> --verify` le pregunta a NotebookLM si las fuentes respaldan las 10
afirmaciones centrales, que es una **selección parcial** por respaldo, no lo que pidió la
persona; `--verify qa1-2,qa3-1` verifica las elegidas y `--verify qa2,qa3` verifica todas las
afirmaciones de esas preguntas del plan, que es lo que pide quien dice «los puntos 2 y 3»
(unas 2 consultas por cada 10). No reemplaza a `ez support`: NotebookLM responde si las fuentes lo dicen, no si lo hallaron. No abras otra corrida para verificar otra parte de la misma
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

El texto que va en la tesis: la persona lo recibe con sus citas y su lista de referencias, y las escribe EZ.

1. `ez draft <corrida> --json` (o `ez draft --project <proyecto>` si son sus PDFs) trae en `statements` lo que se puede afirmar, con los
   estudios de cada cosa, lo que halló cada uno (`quote`) y su `marker`, y en `articles` qué clase de estudio es (`study`). Si en su lugar trae `unverified`, falta `ez support`.
2. Escribe el párrafo en un archivo, en prosa y **sin autores, años ni referencias**. Uno, de 150 a 250 palabras, con lo que responde la pregunta:
   lo demás ofrécelo. Cada hallazgo de un estudio se cuenta una vez. Donde va una cita pon el marker:
   `…aumenta la conductividad [EZ:a1b2c3d4, e5f6a7b8].` queda «(García et al., 2011; Li y Wu, 2015)», y
   `[EZ:en texto a1b2c3d4] hallaron que…` queda «García et al. (2011) hallaron que…».
3. `ez draft <corrida> --check <archivo> --json`. Si algo no se sostiene vuelve en `problems`: un estudio que solo menciona el tema, los que
   hallaron lo contrario o no hallaron ese efecto y no se cuentan, una cifra que no está en la frase de su estudio, una de la versión
   previa que leyó EZ cuando el resumen publicado da otra, una cita escrita a mano. Corrige el texto; no
   cambies un marker por otro para que pase.
4. Si pasa, trae `sheet` y `ready: false`: falta que otro compare cada oración con las frases de sus estudios, porque quien la escribió no ve
   dónde dice de más. Dale ese archivo a un subagente de un modelo intermedio, sin contarle la pregunta: juzga cada estudio de cada
   oración por separado, y si queda algo que no es de ninguno. Repite el comando con `--reader "<qué modelo leyó>"`.
   Lo que objete vuelve en `problems`: acerca la oración a la frase del estudio. Solo se vuelve a leer lo que cambió.
5. Copia `text` y todas las `references` tal cual, sin abreviar autores ni revistas, porque van a la tesis, con `file_link` (ahí está de dónde sale cada oración) y `bibtex_link` para su gestor de
   referencias. Si hay `may_be_second_hand`, antes corrige ese juicio como dice `next_action`. Dile lo que haya en `second_hand` (falta leer el original), `other_versions_read` (EZ leyó otra versión, como la de arXiv o un documento de trabajo: la página y alguna cifra pueden no ser las de la publicada) `left_out` (los que hallaron algo sobre lo mismo y el párrafo no nombra) e `incomplete_references` (hay que completarlas a mano), y que qué
   hizo cada estudio, y que cada oración diga lo mismo, lo decidieron lectores automáticos.

Una corrida sin `ez support` se redacta con las afirmaciones entregadas y sus marcadores de siempre (`[EZ:qa1-2]`, y de `ez recall`,
`[EZ:<corrida>/<id>]` y `[EZ:pdf-…]`), cada una con autor y año: `--check` rechaza los inexistentes, retenidos o renumerados
(`moved_markers`: el id nombra hoy otra afirmación) y lista las oraciones sin marcador, pero no escribe las citas. `ez recall "<pregunta>"
--project <proyecto> --full` recupera el resultado completo; en MCP usa `full=true`. Su `evidence` (`needs_judgment` o `none`) dice si
recuperó algo, no si basta: `answer_assessed` queda en `false` y el juicio es tuyo.

Siempre:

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
