# Plan, cribado y PDFs

Parte de la guía del agente (`docs/ez-host-operator.md`). Léela al armar el plan y en cada
pausa que la nombre.

## Contexto y corrida

1. `ez context --project <proyecto> --json`: registra con `--set <campo> <valor>` solo lo que
   la persona dijo explícitamente y afecta el alcance (idioma, disciplina, inclusiones,
   exclusiones, período, presupuesto). `research_history` lista investigaciones anteriores del
   proyecto; sus respuestas no sustituyen la evidencia que pide la pregunta actual.
2. `ez research "<pregunta natural>" --project <proyecto> --plan-only --json` crea la corrida.
   Con `--reuse <corrida anterior>`, EZ copia sus PDFs verificados y su procedencia. Las
   corridas de un proyecto comparten su notebook: lo ya procesado no se vuelve a subir.
3. Una corrida se reanuda ante una interrupción; cambiar la pregunta o la búsqueda exige otra.

## El plan

Arma el plan con
`ez plan <corrida> --qa "<pregunta>" … --query proveedor:"<texto>" … --json`. Valida sin
escribir en la corrida ni consultar servicios, guarda la propuesta en `proposals/` y devuelve
la estimación. **Muéstrale a la persona la estimación entera antes de pedirle el sí, el dinero incluido**: el
`text` ya dice los minutos y el rango en dólares, y `estimate.cost` trae `who_pays` (es su cuenta de IA, no EZ,
y NotebookLM no gasta tokens de ella), el rango de la verificación y en `basis` de dónde salen esos números y
que dependen de su modelo y su plan. No lo omitas ni lo redondees hacia abajo: el costo lo paga ella y hasta
ahora se enteraba después. Con el visto bueno de la persona, impórtalo con el comando que indica
(`ez continue <corrida> --contract <propuesta> --json`). Para cambiarlo, vuelve a usar
`ez plan`.

1. **Preguntas QA** (`--qa`, una por subpregunta, entre 3 y 5; cada una tarda alrededor de un
   minuto en NotebookLM y van en serie):
   1. Concretas y con el objeto explícito: «¿Qué cambios se midieron en la población definida
      durante el período acordado, y con qué método?», no «¿Qué efectos tiene?».
   2. Una sola cosa por pregunta; si pide dos, divídela.
   3. En la subpregunta de lagunas, termina con «¿qué no responden estas fuentes?».
   4. Sin presuponer la respuesta ni nombrar resultados que la persona espera.
2. **Búsquedas** (`--query`; proveedores `pubmed`, `europepmc`, `openalex`, `semantic`,
   `crossref`): al menos dos formulaciones pertinentes por subpregunta, normalmente en el idioma
   de los artículos: sinónimos, el grupo taxonómico o la población relevante, el mecanismo o el
   método. Sumar palabras a una búsqueda suele estrecharla y no crea por sí solo otra formulación.
   `search_advice` orienta sobre formulaciones y resultados, pero no obliga a ampliar el alcance
   acordado; un núcleo de dos términos compartidos no es por sí solo una restricción que haya que
   corregir. Cada búsqueda trae 25 resultados por proveedor (`--max-results`, hasta 100; no lo
   bajes). `--no-citations` omite la ampliación por citas;
   `--reuse-only`, sin búsquedas, responde solo con la biblioteca del proyecto.
3. **Entrega**: directa (ver `docs/agent/entrega.md`). Si la persona no tiene NotebookLM o no quiere usarlo, `--delivery articles`:
   la corrida busca, criba y descarga igual, y termina en `NEEDS_READING`, con los artículos listos para que `ez support` los lea. No
   le pidas entrar a ninguna cuenta. Las preguntas QA siguen haciendo falta: son las que tienen que contestar las afirmaciones. No uses
   `--delivery verified` salvo que la persona lo pida.
4. **Fuentes obligatorias**: necesitan identificadores verificados y una razón ligada al
   alcance; las fijadas por la persona conservan `locked_by_user: true`. Una política
   `contextual` pendiente necesita una decisión explícita. Las políticas son el único caso que
   justifica editar una copia de la propuesta antes de importarla. No inventes autores, DOI,
   títulos ni referencias.

## Cribado (`NEEDS_SCREENING`)

EZ deja `screening-request.json` con los candidatos (título, año, identificadores, resumen,
`open_access`, `in_project`). Decide cada uno con una razón breve: `include` si es relevante
para el alcance, `exclude` si no, `uncertain` si hace falta el criterio de la persona. Marca
`key` en los pocos incluidos que una persona del área citaría sí o sí. EZ marca además los que cita
al menos uno de cada tres de los que entraron (`key_reason`).

1. Lee el título y el resumen de cada candidato que pueda corresponder al alcance y decídelo con
   su propia razón. `--exclude-rest` es solo para lo claramente fuera de tema: no lo uses si
   excluiría candidatos protegidos por coincidencia con los términos de las búsquedas, incluso
   cuando una formulación tenga una sola palabra significativa. El aviso no obliga a sumar un
   tema o grupo fuera del alcance; decide cada candidato con el alcance ya acordado.
2. No decidas por `open_access`: se incluye por relevancia; un artículo clave sin acceso abierto
   EZ lo busca igual, y si no aparece se le pide a la persona.
3. `in_project: true` significa que ya está verificado en otra investigación del proyecto:
   incluirlo no cuesta descarga ni subida.
4. Consulta a la persona solo por los dudosos y por las fuentes obligatorias.

Registra las decisiones con
`ez screen <corrida> --include "id1,id2: razón" --exclude "id3: razón" --exclude-rest "razón" --key id1 --json`
(`--uncertain "ids: razón"` para los dudosos; `--check` solo valida). Después del primer
cribado, EZ busca en Europe PMC y OpenAlex los artículos que citan a los incluidos y los que
ellos citan, y vuelve a pausar una sola vez («Segunda ronda»); esos candidatos traen
`linked_to_included`, y los que citan tres o más, `cited_by_included`, van primero. Ahí suelen venir los trabajos que todo el mundo cita: si no queda lugar, `included` trae los que ya entraron y puedes
cambiar uno flojo por uno de estos, con `--exclude` y `--include` juntos. Solo se descargan los incluidos, hasta `budgets.max_sources` (40 por
defecto; NotebookLM gratuito admite 50). Las exclusiones quedan con su razón en
`corpus_exclusions`.

Cuando la pregunta reutiliza la base del proyecto (`discovery_mode: reuse_only`) y la base tiene
más artículos que `max_sources`, EZ ya no se detiene: elige con la búsqueda local los que van a
NotebookLM y deja el resto fuera de ESA pregunta con la razón `beyond_notebook_capacity`. Esos
artículos siguen en la base y se consultan en local sin límite. Decile a la persona a cuántos de
sus artículos fue la pregunta y cuántos tiene la base, que es lo que dice `progress.say`, y no
tomes lo que quedó fuera como ausencia: es una elección de a qué preguntar, no evidencia.

## PDFs y bandeja

1. **`NEEDS_COPIES`**, después de descargar, si falta algún artículo clave. Es para ti, no para la persona: no le preguntes nada todavía.
   Busca en la web cada uno de los de `copies-request.json` por su título y sus autores, y también con el título que tuvo como documento de
   trabajo: el repositorio de la universidad de cualquiera de ellos, su página, una serie de documentos de trabajo. Pasa las
   direcciones juntas: `ez continue <corrida> --copy "<source_id>=<url>" --copy "<source_id>=<otra url>"`. No bajes tú los PDFs: EZ los
   baja y comprueba que sean ese artículo. No uses sitios que reparten artículos sin permiso ni saltees un acceso cerrado o un captcha.
   Hasta dos búsquedas por artículo, sin limitarlas a un sitio, y solo de los de esa lista: en una prueba, veinte búsquedas costaron más
   que leer los artículos. Pasa una sola vez por corrida; si no encuentras ninguna, `ez continue <corrida>`.
2. **`NEEDS_USER_PDFS`**: los clave que siguen faltando (`[clave]` en `pdf-request.md`). Muéstralos como lista (título, revista, año
   y enlace al DOI), con las vías honestas que trae el archivo y el enlace a la bandeja, y pregúntale si tiene alguno; si no,
   `--skip-missing`. Los que no son clave quedan listados en
   `pdf-request.md` y en el informe sin detener la investigación: no se los pidas uno por uno;
   menciónalos en la entrega y ofrece sumarlos después con `ez add "<pdf>" --project <proyecto> --doi <doi>` si los consigue.
3. Cada descarga fallida informa en `corpus_exclusions[].routes` qué rutas se probaron; la
   respuesta compacta trae solo cuántas fueron (`routes_tried`) y la lista entera está en
   `--full`. Si aparece `unpaywall (missing_email)`, pide un correo de contacto y guárdalo con
   `ez setup --unpaywall-email`. La respuesta compacta lista las primeras quince exclusiones
   accionables; de las demás trae su DOI o su identificador en `omitted_exclusion_ids`, así que
   puedes decir si un artículo concreto quedó afuera sin pedir `--full`.
4. Un estudio que la persona nombra («mi tutora me habló de uno de…») no necesita otra investigación ni un plan: `ez add --paper "<autores y
   título, o DOI>" --project <proyecto>`. Sin DOI, EZ devuelve candidatos y no carga nada; con el DOI busca una copia abierta, también la de un
   documento de trabajo del mismo estudio, y la suma. Después `ez support --project <proyecto>` dice si cambia algo de lo ya afirmado. Tarda hasta
   dos minutos. Si no hay copia, da el enlace y pide el PDF.
5. Un PDF puntual dentro de una corrida: `ez rescue <corrida> --source <id> --import <pdf>`. Una carpeta:
   `ez rescue <corrida> --import-folder <carpeta>`, que asigna cada PDF a su fuente por título
   e identificadores impresos y lista los que no pudo asignar.

## Identidad (`NEEDS_IDENTITY_CONFIRMATION`)

EZ confirma solo un PDF cuando la primera página trae el título entero y el DOI del artículo, o el título entero y todos sus
autores sin el DOI de otro trabajo, como la copia de un autor o la de arXiv. Los demás quedan aquí
(`identity_review`). Cada entrada trae en `header` el comienzo de la primera página del PDF y los
DOI que aparecen ahí (`dois_in_page`): coteja título, autores y DOI contra eso. **No abras el PDF**
salvo que falte el `header` o no alcance para decidir: un PDF entero puede pesar cientos de miles de
tokens y después viaja en cada llamada que hagas. Confirma juntos los que coincidan con
`ez rescue <corrida> --confirm-identity --source id1,id2 --reviewer host_agent` (no atribuyas a
la persona un cotejo que hiciste tú). Si uno es clave (`key`), díselo. Los que no coincidan
quedan fuera con `ez continue --skip-missing`. La validación estructural no prueba identidad;
una versión ya subida no se reemplaza en silencio.

## Procesamiento en NotebookLM

Tras subir PDFs, EZ espera hasta 4 minutos el procesamiento. Si unos pocos (hasta 1 de cada 5)
siguen sin procesar, sigue sin ellos: quedan en `corpus_exclusions` como `processing_stuck` y
se vuelven a comprobar en el próximo `ez continue`. Con `quota_exhausted`, NotebookLM llegó al
límite de la cuenta: avisa y continúa más tarde, sin repetir el trabajo. No agregues ni borres
fuentes de un notebook de EZ a mano.

La identidad confirmada del PDF no equivale a verificar una afirmación. Un marcador válido solo
identifica un registro; el pasaje debe haberse localizado y la afirmación debe pasar el cotejo
automático antes de llamarla verificada.

## Extracción por fuente (`ez curate`)

Una fuente cargada no deja conocimiento en la base hasta que alguien le pregunta algo. `ez curate
--project <proyecto> --plan` arma, sin preguntar nada y sin gastar un token, las seis preguntas que se le
harían a cada fuente que todavía no dejó ninguna afirmación, y estima cuántas preguntas y cuántos minutos
son. Muéstraselas a la persona antes de ejecutar: las preguntas son suyas y puede corregirlas.

Cuidado con qué quiere decir «extraída»: solo que la fuente dejó al menos una afirmación en alguna
investigación anterior, que es una vara baja. En el corpus real 29 de 30 fuentes la pasaban y el plan listaba
una sola. Con `--thin N` entran también las fuentes con N afirmaciones o menos, ordenadas de menos a más, que
es lo que conviene para una muestra.

`ez curate --project <proyecto> --source <id> --run` extrae **una sola** fuente: le hace esas preguntas a
NotebookLM, como un minuto cada una, y después coteja cada pasaje citado contra la página del PDF que
nombra. `passages_checked` son los pasajes que se encontraron en la página que citan, sea literalmente (`literal`) o
con el formato nivelado (`format`: saltos de línea, palabras cortadas por un guion, comillas tipográficas y
guiones largos), con los espacios ignorados (`spacing`, porque NotebookLM también pega palabras que la página
separa: «resistance in Mtb.Association of»), partido en dos o tres tramos por algo que la página mete en el
medio (`in_pieces`, con `pieces`: un número de página o un signo que la cita no conservó, caídos adentro del
pasaje), o empezando ahí y siguiendo en la página de al lado
(`spans_pages`, que dice en `continues_on` dónde termina). Un pasaje que está entero en la página siguiente no
cuenta: ese es `another_page`. Los números, los signos, las mayúsculas y la puntuación **no** se nivelan: un
`-2` que dice `2` no es el mismo pasaje. Por eso en `in_pieces` los huecos son cortos y no pueden
tener ninguna letra: una cita que dice «aumentó» donde la página dice «no aumentó» se leería como dos tramos con
el «no» en el hueco. Un hueco con cifras solo pasa si cae en medio de la prosa, que es donde cae un número de
página, y nunca al lado de un signo de número. `passages_unchecked` son los que no están comprobados ahí, con su
nivel y su motivo: `another_page` dice en qué otra página del mismo PDF aparece, y `words_only` que en esa
página están casi todas sus palabras pero no el pasaje tal cual, que es lo que pasa con columnas, tablas y
leyendas de figura, donde NotebookLM lee en otro orden que la extracción local. Nada de eso los convierte en
falsos, pero sí significa que no se cotejaron: si usas uno, dilo así y lee la página con `ez pdf --source`.
Encontrar el pasaje tampoco dice que responda la pregunta: eso lo juzgas tú al leerlo.

Cada pasaje que `ez recall` sirve trae, además de la página que su fuente citó (`page`), la página donde el
texto está de verdad (`page_found`) y con qué nivel se encontró (`page_level`), y `continues_on` cuando empieza
ahí y sigue en la siguiente. La página citada no se pisa, porque lo que dijo la fuente es parte del registro,
pero **se cita `page_found`**: de 13 citas leídas a mano sobre los artículos reales, 5 estaban una página
corrida, así que una tesis las citaría mal. Cuando alguna no coincide, el `next_action` de recall lo dice.

Cada afirmación que dejó una extracción queda marcada con `from_extraction`, por el `plan.extraction` de su
contrato o por la pregunta con que `ez curate --run` abre la corrida, para que las corridas hechas antes de
que ese campo existiera también se reconozcan, y `ez recall` informa cuántas
son en `claims_from_extraction`. Cuentan para el veredicto de cobertura como cualquier otra, y
medido sobre el corpus real da lo mismo: con las 530 extraídas cargadas el banco acierta 0,812, igual que con
las 177 originales, y los cinco errores graves son los mismos cinco. El puntuador del banco v3 toma
`--sin-extraidas` para volver a comprobarlo cuando la base crezca.

Aparte van también las que traen un número que no está en ninguno de sus pasajes ni en sus páginas:
`claims_with_numbers_off_the_page`, con los números. Se comparan contra la unión de todo lo que la afirmación
cita, no contra cada cita por separado, porque una afirmación con varias citas toma sus números de varias. Las tres afirmaciones que un lector juzgó sin respaldo en
la muestra del piloto eran de ese tipo, y las tres citaban la leyenda de una figura suplementaria, que el texto
extraído del PDF no trae.

Aparte van las afirmaciones que dicen que el trabajo **no** trae algo: `claims_asserting_absence`. Una página
no prueba una ausencia, así que esas no se cotejan ni se cuentan como comprobadas, por más que traigan un
pasaje literal. En la muestra del piloto, 6 de las 15 afirmaciones que un lector juzgó «respalda en parte» eran
de ese tipo.

Un desfase constante de páginas por fuente se buscó y no existe: en el piloto, 506 citas estaban en la página
que citan y solo 6 corridas por tres, así que cuando el texto está en otra página lo dice `another_page` con
su número, y no hay ninguna corrección automática que aplicar.

Si el proyecto no tiene tema declarado en su contexto, la pregunta por el tema no se hace: no se le pregunta
a NotebookLM por el nombre interno del proyecto, que es un identificador y no un tema. El plan lo avisa con
`subject_missing`; preguntale a la persona de qué trata y guardalo con
`ez context --project <proyecto> --set goal "<el tema en sus palabras>"`.

Cada pregunta se le hace a NotebookLM acotada a esa sola fuente, no solo pidiéndoselo en el texto: pedirlo en
el texto no alcanza. En el piloto, preguntando sobre todo el notebook, 25 de 34 citas a otra obra salieron de
otro trabajo del mismo autor que está en el corpus.

De a una fuente por vez, a propósito. Si NotebookLM pide iniciar sesión o avisa de un límite de uso,
detente y avisa en lugar de insistir. Nada de esto carga, cambia ni borra una fuente en el notebook de la
persona.
