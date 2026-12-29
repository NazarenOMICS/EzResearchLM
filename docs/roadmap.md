# Hoja de ruta de EZ

Actualizada: 2026-10-12. Este es el **único plan vigente**. Reemplaza a la
auditoría P1–P14, al plan v2 por fases (0–7), a la lista de mejoras pendientes y a
`docs/history/plan-refactor-v6.md`. Esos documentos quedan como registro del porqué de cada
cambio. `docs/history/ez-refurbish-implementation-plan.md` y `docs/history/refurbish-progress.md` son
anteriores a todo esto y solo tienen valor histórico.

Cada ítem tiene un dueño: **código** (se hace en el repositorio y se valida offline)
o **usuario** (requiere la cuenta de NotebookLM, una máquina Windows o el criterio de
una persona).

## 1. Dónde estamos

Corrida en vivo v6, M2 sobre PDFs ya cargados
(`gold_set_benchmark/resultado_ezresearchlm_v6.md`):

| Modo | Afirmaciones | Consultas | Minutos |
|---|---:|---:|---:|
| Directo | 102 | 5 | 7 |
| Verificado | 9 de 10 | +2 | +7 |

En v5 la misma misión entregó 0 de 14 en 20 minutos.

Corrida v6b (`gold_set_benchmark/resultado_ezresearchlm_v6b.md`):

1. **Desde cero**, en un proyecto nuevo: 6,5 minutos en total, con 4 preguntas y
   4 consultas a NotebookLM. Se cribaron 49 candidatos, se incluyeron 15 y se
   descargaron 10. Las 5 descargas fallidas fueron `routes_exhausted`. Entregó 84
   afirmaciones.
2. **M2 directo:** 103 afirmaciones en 5,8 minutos; ninguna se unió con otra.
   Con `--verify`, 8 de 10 en 5,5 minutos más.
3. **Precisión del modo directo:** en 20 afirmaciones al azar, 18 respaldadas,
   2 parciales y 0 no respaldadas (90 %). Con n = 20, el intervalo de confianza al
   95 % va de 70 % a 97 % (Wilson).

Corrida v6c (`gold_set_benchmark/resultado_ezresearchlm_v6c.md`), desde cero con
Unpaywall configurado:

1. 5,3 minutos hasta la entrega directa.
2. 8 de 15 descargas fallaron; 2 se rescataron con PDFs del usuario. Las rutas
   registradas fueron sobre todo `access_denied`, `tls_downgrade` y `rate_limited`.
   Unpaywall configurado no cambió el resultado: la hipótesis de B6 queda descartada.
3. 87 afirmaciones: 20 en el cuerpo y 67 en el anexo; ninguna unida.
4. `--import-folder` no asignó ninguno de los 2 PDFs.

**Qué no sabemos todavía:**

1. cómo se compara EZ con ChatGPT con búsqueda y con NotebookLM manual;
2. si la instalación funciona en un Windows limpio y en Claude Desktop.

## 2. Hecho

**Auditoría y plan v2:**

1. Fase 0: una sola rama; Anna's Archive fuera; aviso de versión preliminar.
2. Fase 1, rigor:
   1. revisión versionada por corpus;
   2. bibliografía completa en cada cita;
   3. retenciones, preguntas omitidas y exclusiones registradas;
   4. señales coherentes;
   5. detección de cuota agotada;
   6. validación en seco `--check`.
3. Fase 2, corpus:
   1. cribado con tope de fuentes;
   2. deduplicación DOI, PMID y PMCID;
   3. PDFs duplicados por hash;
   4. identidad por PMID o PMCID;
   5. lagunas clasificadas por causa;
   6. conteo de consultas.
4. Fase 3, entregables: `report.md`; redacción con `ez draft` y marcadores `[EZ:<id>]`.
5. Fase 4, lanzamiento parcial: README humano; capa legacy separada; canary de NotebookLM.
6. Fase 5, madurez:
   1. `ez research --update` con diferencias;
   2. revisión humana con `ez verify`;
   3. aviso de números ausentes en los pasajes.
7. Fase 6: extensión experimental de Claude Desktop (servidor MCP y paquete `.mcpb`).

**Refactor v6:**

1. Retención por afirmación, no por subpregunta.
2. Verificación con cualquier fuente del corpus.
3. Revisión que se corrige sola.
4. Notebook por proyecto y conversación nueva por pregunta (`--new`).
5. Modo directo por defecto.
6. Búsqueda y descarga en paralelo.
7. Espera interna del procesamiento.
8. PDFs atascados excluidos sin frenar la corrida.
9. Oraciones repetidas unidas y resumen "Lo central".
10. `ez continue --verify`.
11. Tiempos explicados al usuario.

**Decisiones tomadas:**

1. Una afirmación fallida no arrastra a su subpregunta.
2. La entrega directa es la opción por defecto y la verificada queda para redactar.

## 3. Descartado o reemplazado

1. Protocolos de verificación v3 y v4 (pasajes en la pregunta, lotes grandes): rompían la entrega en vivo. Los reemplaza v5.
2. Plantilla compacta de revisión QA para el agente: la reemplazan el modo directo y `--verify`.
3. Un notebook por corrida: lo reemplaza el notebook por proyecto.
4. Consultas paralelas a NotebookLM: se suponía que con `--new` en un mismo notebook tenían que ir en serie. MEDIDO EN VIVO el 2026-12-24 y construido el 2026-12-25: van de a dos sin mezclarse; ver la entrada «Preguntar de a dos» al final.
5. Parámetro `min_oa`: pertenece a los wrappers legacy y no afecta a `ez`. No se toca.
6. Entrega progresiva en dos tandas: con notebook compartido y modo directo, la primera respuesta ya llega en minutos. Se reconsidera solo si la corrida desde cero tarda demasiado.

## 4. Pendiente, en orden

### Próxima sesión (desde 2026-10-09)

Todo lo anterior está en `main`. El orden para retomar:

1. **Prueba real en Windows con Codex**, desde un clon nuevo de `main` y con
   un perfil temporal aislado. Usar una pregunta independiente del gold set y comprobar:
   1. plan con `ez plan` y cribado con `ez screen`, sin JSON ni scripts escritos por el agente;
   2. segunda ronda de cribado por citas y cuántos artículos agrega;
   3. seguimientos en orden: afirmaciones entregadas, `ez recall`, `ez ask`, `ez research`;
   4. preguntar por un identificador ausente del corpus: debe ofrecer buscar, no responder de memoria;
   5. un párrafo de tesis con marcadores y `ez draft --check`;
   6. alargar la charla hasta que el agente compacte el contexto y repetir un seguimiento.

   Primer intento (2026-10-11, Codex): el login de NotebookLM se cerró solo. `ez setup
   --install-notebooklm` instalaba `notebooklm-py` sin el extra `[browser]`, es decir, sin
   Playwright. Corregido: se instala `notebooklm-py[browser]` y `ez setup --check` informa
   `login_browser_missing` en una instalación anterior. La prueba se repite desde cero.

   Dependencias (2026-10-11): salió `lxml`, que nadie importaba. PyPDF2, abandonada en la
   3.0.1, se reemplazó por `pypdfium2` para el texto (identidad, `--import-folder`, páginas) y
   por `pypdf` para la validación estructural y los metadatos. Sobre 68 PDFs de corridas
   anteriores, la identidad verificada pasó de 31 a 40, sin perder ninguna, y leer todas las
   páginas, de 149 s a 13 s. `pyflakes` quedó en el extra `dev`.

   Segundo intento (2026-10-11, Codex): con «descargalo en documents», el agente clonó y se
   detuvo, sin presentarse ni guiar. La sesión había empezado en una carpeta vacía y nunca
   cargó `AGENTS.md`. Corregido: los README tienen una sección para el agente y `AGENTS.md`
   y `CLAUDE.md`, una regla de primer contacto; `ez setup --check` devuelve `introduction`
   con ejemplos de lo que se puede pedir. Los ejemplos de la guía del agente ya no usan el
   tema del gold set, y un test lo controla.

   Tercer intento (2026-10-11, Codex): con el mismo pedido, el agente solo corrió `git clone`
   y no abrió ningún archivo, así que nada del repositorio podía guiarlo. El mensaje que
   sugieren los README ahora pide instalar, leer `AGENTS.md` y guiar paso a paso. Con ese
   mensaje, la prueba del usuario funcionó mejor.

   Cuarto intento (2026-10-11, Codex): la ventana de login se abrió y se cerró al instante dos
   veces. EZ tomaba el `notebooklm` de otro agente (Hermes) que estaba antes en el PATH, y el
   perfil de navegador guardado tenía una sesión a medias (`Missing required cookies: SID`):
   el login la daba por buena y cerraba. Corregido: EZ usa primero su instalación aislada,
   `login_command` lleva `--fresh`, la sesión a medias se informa como `incomplete_login` y
   la guía pide abrir el login en una ventana visible.

   Quinto intento (2026-10-11): la ventana seguía cerrándose. Causa reproducida en local: sin
   sesión, NotebookLM lleva a su portada pública (`notebook.google.com/trynow`), que
   `notebooklm login` (0.8.0 y 0.8.4) toma por una sesión iniciada. Corregido: `ez setup
   --login` abre su propia ventana de Google, desprendida del agente, espera la cookie de
   sesión de Google (solo su nombre) y recién entonces corre `notebooklm login`. Probado en
   local: la ventana queda abierta y visible, cerrarla da `browser_closed` y una sesión real
   termina en `ready` con `notebooklm list` funcionando. Falta el ingreso de una persona
   desde cero en esa ventana.

   Login probado por el usuario (2026-10-11). Primera entrega: las afirmaciones se mostraban solo
   con su marcador. Ahora `ez status --answer`, `ez draft`, `ez recall` y el informe dan la cita
   de autor y año de cada afirmación (`citation`, «García et al., 2021»), y la guía pide
   mostrarla antes del marcador.

   Prueba larga con Codex (2026-10-11), M2: 2 de 10 artículos clave en el corpus. Schubert 2017 y
   tcsw.2018 se descargaron pero quedaron fuera en silencio por identidad no confirmada: el DOI
   impreso estaba cortado por un salto de línea o seguido del punto de la oración. Corregido: el
   DOI cortado se une y el punto final se acepta; un PDF descargado sin identidad confirmada pausa
   con `NEEDS_IDENTITY_CONFIRMATION` en vez de quedar fuera. Sobre los PDFs de esa corrida y los 68
   anteriores, la identidad automática ganó esos dos artículos y otro más, sin perder ninguno.

   Costo de las esperas (misma prueba): 37 M tokens de entrada; el 41 % se fue en 118 consultas de
   espera, porque Codex esperaba de a 30 s y `ez status` devolvía 56 KB (97 KB con `--answer`).
   Codex permite esperar hasta 5 minutos con un `write_stdin` vacío. Cambios: JSON sin sangría y
   resumido por defecto (`--full` para todo; 6,8 KB y 10 KB), `ez wait`, que vuelve cuando la
   corrida se pausa o termina, y la guía de esperas largas. Reproduciendo la sesión con estos
   cambios, el costo estimado baja a unos 22 M (−41 %).

   Base local (misma prueba): varios `ez ask` (1 a 2 minutos cada uno) buscaban datos literales: la
   referencia de Schubert, si existía «Smith 2019», condiciones de cultivo. `ez recall` busca ahora
   también en el texto de los PDFs del proyecto, página por página (con caché), y devuelve pasajes
   literales con `[EZ:pdf-<hash>-p<página>]`, autor y año, y si están en la lista de referencias;
   `ez draft --check` valida esos marcadores. En el proyecto real respondió esas tres preguntas en
   7 a 11 segundos. El umbral de cobertura sigue sin medición.

   Instalación (misma prueba): Codex instaló EZ en la carpeta temporal de su chat, los informes
   quedaron en `~/.ezresearch` (oculta) y en un chat nuevo hubo que pegarle la ruta. Ahora el agente
   pregunta dónde instalar (`Documents\EZresearchLM` por defecto), `ez setup --projects-dir` deja
   los proyectos en una carpeta visible y mueve los anteriores, y `~/.ezresearch/install.json`
   dice dónde está `ez`; el README trae un mensaje para retomar en un chat nuevo.

   Búsqueda y cribado (misma prueba): el plan buscó una sola frase en tres proveedores, con 20
   resultados, y el cribado excluyó 69 candidatos con una razón genérica; entre ellos, Lim 2019,
   que tenía todos los términos de la búsqueda. Ahora `--exclude-rest` no alcanza a candidatos
   con todos los términos de una búsqueda del plan (19 en esa corrida): se deciden uno por uno.
   `ez plan` avisa (`search_advice`) con una sola formulación o menos de 25 resultados, y la guía
   ya no pide preferir artículos abiertos al cribar.

   Modo de entrega (misma prueba): Codex eligió la entrega verificada «porque es para una tesis»;
   leyó cada respuesta de QA, escribió la revisión a mano y entregó 5 afirmaciones. La guía y
   AGENTS.md piden ahora la entrega directa siempre y `ez continue --verify` (automático) para
   redactar; `ez plan --delivery verified` lo advierte en `search_advice`, y `ez draft` avisa si
   las afirmaciones no están verificadas.

   NotebookLM sin intervención manual (misma prueba): tras renovar el login, EZ no reintentó una
   creación de notebook que nunca había ocurrido y Codex lo creó a mano; un corte de red hizo que
   relanzara `ez ask` tres veces, con una corrida nueva cada vez, y el proyecto figuraba con 12
   «investigaciones». Ahora, si ningún notebook tiene el título de la corrida, EZ lo crea de nuevo;
   `ez ask` retoma la misma pregunta sin respuesta en su corrida, y las preguntas de seguimiento se
   cuentan y listan aparte (el proyecto real: 3 investigaciones y 9 seguimientos). Sigue pendiente
   que el agente rotule los datos externos («fuente externa, no del corpus»): en la prueba, la
   entrada de UniProt salió sin rótulo pese a la regla.

   Lo que lee el agente (2026-10-11): AGENTS.md mezclaba operación y desarrollo, y pedía leer
   completa una guía de 30 KB que repetía sus secciones; en la prueba se leyó tres veces y quedó
   en el contexto de cada llamada. Ahora AGENTS.md (3,3 KB) es solo para operar, el desarrollo
   está en `docs/development.md`, CLAUDE.md importa AGENTS.md, la guía tiene un núcleo de 10,5 KB
   y secciones en `docs/agent/` que cada pausa nombra en `read`, y `operator_reminder` bajó de 557
   a 341 caracteres. Lo que un agente lee al empezar pasa de ~37 KB a ~14 KB; falta medirlo en vivo.

   Antes de la próxima prueba (2026-10-11): la sección «Installation (for the agent)» del README
   mandaba clonar en la carpeta de documentos sin preguntar, y el agente la lee antes de tener
   `AGENTS.md`. Ahora pide preguntar la carpeta, igual que «For the agent». `SETUP.md` explica
   `install.json`, `ez setup --login` y `--projects-dir`, y ya no remite a `docs/history/`. Los
   datos de la prueba anterior quedaron en `~/.ezresearch-prueba-2026-10-11`, para que la prueba
   arranque desde cero y sirvan de base para medir `ez recall`.

   Artículos clave perdidos en la prueba anterior (2026-10-11, analizado con los datos de la
   corrida y búsquedas en vivo, sin repetir la prueba). De los 8 que faltaron, 4 no aparecieron en
   la búsqueda, 2 se excluyeron en el cribado y 2 se descargaron sin identidad confirmada (ya
   corregido):
   1. Las dos búsquedas del plan eran una sola formulación: la segunda solo agregaba palabras a la
      primera (en PubMed, de 20 resultados a 0) y ambas tenían el mismo organismo y fármaco. Con el
      grupo cercano o el blanco del fármaco, 3 de los 4 perdidos salen entre los 6 primeros de algún
      proveedor; el cuarto está en los puestos 31 y 62 de la búsqueda original. Ahora `ez plan`
      avisa en `search_advice` cuando una búsqueda contiene todos los términos de otra y cuando
      todas comparten un núcleo de dos o más términos, y `docs/agent/corpus.md` lo explica.
   2. La ampliación por citas encontró 3 de los 4 entre 625 registros nuevos, pero quedaron en los
      puestos 77, 381 y 112, y al cribado pasan 40. El puntaje compara con la pregunta y las QA en
      español; usando solo las palabras de las búsquedas, los puestos pasan a 47, 308 y 32 y los 4
      que el agente incluyó suben. Con una sola corrida no se cambia: se mide en la próxima.
   3. Uno de los excluidos en el cribado ya lo protege la regla de `--exclude-rest`. El otro (2024)
      no nombra el fármaco en el resumen; rescatarlo exige saber que su vía es la que el fármaco
      afecta, y no se fuerza con código.

   Medición de `ez recall` (2026-10-11), sin repetir la prueba: los 9 seguimientos de la sesión de
   Codex, repetidos con el código actual sobre el proyecto tal como estaba en cada uno, comparados
   con lo que respondieron `ez ask` y Codex. `ez recall` habría evitado NotebookLM en 3; dio por
   suficientes 2 que no lo eran: crecimiento sin datos (0,62) y «Smith 2019», que no existe (0,67).
   Los aciertos suficientes tenían 0,60, 0,64 y 0,83: ningún umbral separa los casos, así que el
   0,6 queda. Los pasajes de PDF nunca cambiaron una decisión: las 9 consultas estaban solo en
   español y los PDFs en inglés, así que coincidían en el nombre del organismo y ganaban tablas de
   cepas y listas de referencias; con los términos en inglés, los pasajes pasan a ser los
   pertinentes. Cambios:
   1. Un trabajo nombrado en la pregunta (autor y año, o DOI) que no está entre las fuentes del
      proyecto impide `sufficient` y aparece en `named_works_absent`, con su aviso.
   2. Los pasajes de listas de referencias se siguen mostrando pero no cuentan para
      `pdf_coverage`.
   3. `query_language_mismatch` avisa cuando menos de 3 palabras de la consulta que no son nombres
      propios aparecen en los PDFs; en la sesión, 7 de las 9 consultas.


   Afirmaciones que salen de listas (2026-10-11), medido sobre las respuestas guardadas de la
   prueba anterior, sin consultar NotebookLM. NotebookLM responde en listas anidadas por estudio
   y condición, y EZ guardaba cada viñeta suelta: 176 de 262 afirmaciones eran fragmentos como
   «Concentración de EMB: 10 µg/ml», sin decir de qué estudio ni de qué condición. Además, 92
   tenían LaTeX crudo (`\(10\text{ }\mu\text{g/ml}\)`), y de las 18 uniones de afirmaciones
   repetidas, 16 juntaban el mismo fragmento de condiciones o estudios distintos, mezclando sus
   pasajes. Así falló el seguimiento de condiciones de cultivo en `ez recall`. Cambios:
   1. Cada afirmación guarda en `context` los títulos y rótulos bajo los que estaba; el informe,
      `ez status`, `ez draft`, `ez ask`, las notas del proyecto, `ez recall` y la verificación lo
      usan. Los títulos y las viñetas que solo rotulan dejan de contarse como oraciones.
   2. El LaTeX simple pasa a texto plano (µg/ml, °C, OD600, ≈, letras griegas).
   3. Dos afirmaciones con distinto contexto ya no se unen por tener el mismo texto.

   Resultado sobre esas respuestas: 193 de 193 fragmentos con contexto, LaTeX en 0 afirmaciones y
   2 uniones, ambas legítimas. Las corridas ya entregadas conservan su `answer.json`; el cambio
   vale para las entregas nuevas.

   Base offline (2026-10-11), revisada con la carpeta del proyecto y la sesión de la prueba
   anterior. `ez recall` evitó NotebookLM en 3 de 9 seguimientos (medición anterior); el agente
   lo usó antes de `ez ask` en los 9. Cambios:
   1. Notas y claves BibTeX con el autor equivocado: con los autores en una cadena unida por «;»,
      `citation_key` tomaba al último (5 de 12 notas, también en `ez export`), y las listas de
      PubMed unidas por comas y la «ß» rompían la clave y la cita visible. Ahora toma al primero
      en los tres formatos, y cada nota de fuente lleva su cita y sus autores.
   2. Cada `ez recall` pesaba de 27 a 39 KB en el contexto del agente, porque cada pasaje repetía
      su fuente completa. La salida resumida lleva un pasaje recortado por afirmación y los 4
      mejores pasajes de PDF, unos 8 KB; `--full` trae todo.
   3. El agente escribió `ez recall <corrida> "<pregunta>"` y `ez recall <proyecto> "<pregunta>"`
      y recibió un error de argparse; sin `--project`, buscaba en un proyecto «general» vacío y
      terminaba en `ez ask`. Ahora entiende esas formas, usa el único proyecto si hay uno y, si
      no, lista los proyectos con la forma correcta.
   4. Cada seguimiento copiaba todos los PDFs del proyecto: 139 copias de 15 PDFs, 324 MB en un
      día. Entre corridas los PDFs se comparten con hardlinks (copia si el disco no los admite);
      lo que la persona importa de sus carpetas se sigue copiando.

   Pendiente (base online): al retomar una creación de notebook interrumpida, EZ adopta el
   notebook pero no lo marca como del proyecto, así que no entra en `notebooks.json` y la corrida
   siguiente crea otro y vuelve a subir los PDFs. Pasó en la prueba anterior.
2. **Evaluar la corrida** con el protocolo separado de evaluación; no mostrar al operador
   los autores, identificadores ni resultados esperados del gold set durante la ejecución.
3. **Medir `ez recall`**: en cuántos seguimientos alcanzó sin consultar NotebookLM y si
   alguna vez se interpretó una coincidencia como respuesta completa. La cobertura léxica no
   decide suficiencia; cualquier cambio de umbral exige una evaluación independiente.
4. **A3**: comparación con ChatGPT con búsqueda y con NotebookLM manual.
5. **C1 y D2**: instalación en un Windows limpio solo con el README, y prueba de la extensión
   de Claude Desktop.
6. **C4**: igualar versiones, fijar la extensión a una etiqueta y publicar `v0.3.0`.
7. Deuda técnica T2 a T5, después del lanzamiento.

### Ronda 7 (2026-10-08): mejoras iterativas antes de la comparación

Hecho y validado offline:

1. Acceso abierto en el cribado, consultado a OpenAlex.
2. Pedido temprano de PDFs (`NEEDS_USER_PDFS`, `pdf-request.md`, `--skip-missing`).
3. Páginas por pasaje.
4. `ez export`.
5. Estimación de tiempo.
6. Onboarding paso a paso (`onboarding` en `ez setup --check` y guion de primera conversación).
7. Guía para escribir preguntas QA.
8. Medidor `gold_set_benchmark/puntuar.py`.
9. Pedido de artículos clave sin acceso abierto antes de descargar (`NEEDS_KEY_PDFS`, `key-pdfs.md` con enlaces al DOI).
10. Carpetas por proyecto: bandeja de PDFs que EZ toma sola, informes con su `.bib` e índice `README.md` (`docs/carpetas.md`).
11. Elección de proyecto ante cada pregunta (`ez projects --suggest`) y biblioteca del proyecto: PDFs verificados reutilizados sin descargar, respuesta solo con lo que ya hay (`reuse_only`).

12. Enlaces al DOI en cada lista de artículos, opciones para elegir con un clic (`choices`) y
    carpetas en inglés (`inbox/`, `reports/`, `README.md`) con migración de las anteriores.
13. Preguntas de seguimiento con `ez ask`, respondidas solo con la biblioteca del proyecto.
14. Barandas contra la deriva del agente (2026-10-09), tras una prueba con Codex en Windows en
    la que, después de compactar el contexto, el agente respondió con búsqueda web y sin el
    corpus: reglas fijas al inicio de AGENTS.md, CLAUDE.md y la guía; `operator_reminder` en
    cada salida JSON; `ez plan` y `ez screen` para que el agente no escriba JSON a mano;
    aviso en `docs/history/`.
15. Cobertura (2026-10-09): `ez plan` pide 25 resultados por búsqueda y proveedor (antes, sin
    `max_results`, eran 5); ampliación por citas en Europe PMC y OpenAlex con una segunda
    ronda de cribado; `ez ask` informa `evidence` y, si la biblioteca no alcanza, ofrece
    buscar artículos nuevos en vez de dejar que el agente complete. Falta medirlo en vivo
    contra el gold set de M2.
16. Memoria del proyecto (2026-10-09): en cada entrega EZ reescribe `projects/<p>/notes/`,
    un vault de Obsidian con los pasajes citados por fuente y las afirmaciones por
    investigación, y `ez recall` busca en ellos sin consultar NotebookLM. Los marcadores
    `[EZ:<corrida>/<id>]` permiten citar afirmaciones de otras investigaciones del proyecto
    y `ez draft --check` los resuelve. Reemplaza la búsqueda con QMD de la versión anterior.
    Falta medir cuántos seguimientos resuelve sin consultar NotebookLM.

Ciclo de iteración desde ahora:

1. Correr M1, M2 y M3 sin abrir el gold set.
2. Puntuar con `puntuar.py`.
3. Corregir.
4. Repetir hasta que el puntaje deje de mejorar.

Recién entonces sigue A3.

### Fase A. Medir (bloquea todo lo demás)

| ID | Tarea | Dueño | Puerta |
|---|---|---|---|
| A1 | ~~Corrida v6b~~ **Hecho** (2026-10-08). La precisión del modo directo fue de 90 %: supera la regla del 80 % y el modo directo sigue siendo el valor por defecto | usuario | `gold_set_benchmark/resultado_ezresearchlm_v6b.md` |
| A2 | Acuerdo humano del modo verificado: 30 afirmaciones juzgadas con `ez verify` | usuario | Porcentaje de acuerdo publicado |
| A3 | Benchmark M1 a M3 con ChatGPT con búsqueda y con NotebookLM manual, según `gold_set_benchmark/reglas_benchmark.md`, y M3 (control negativo) con EZ | usuario | Planilla con referencias inventadas, precisión y tiempo por sistema |

**Regla de decisión:**

1. Si la precisión del modo directo (A1) es menor al 80 %, el modo verificado pasa a ser el valor por defecto.
2. Si EZ no supera a las alternativas en referencias inventadas y precisión (A3), se revisa el producto antes de distribuirlo.

### Fase B. Arreglos que salen de la medición

| ID | Tarea | Dueño |
|---|---|---|
| B1 | Corregir lo que muestren A1 a A3 (lentitud de la corrida desde cero, oraciones mal cortadas, falsos positivos) | código |
| B2 | Corpus inicial más chico: `budgets.max_sources` de 40 a 15, con ampliación cuando una subpregunta queda sin respaldo; priorizar rutas con identidad segura (PMC, Unpaywall) | código |
| B3 | **Hecho:** `ez rescue --import-folder` asigna cada PDF de una carpeta a su fuente por título e identificadores impresos; `--confirm-identity` acepta varios IDs. Tras v6c, que no asignó ninguno, también se asigna por título completo, DOI en el texto o DOI en el nombre del archivo, con la identidad pendiente de confirmar | código |
| B4 | Decidir la verificación por cita textual: mantenerla, exigir revisión humana o quitarla, según cuántas veces aparezca `verification_quote` en A1 a A3 | decisión |
| B5 | **Hecho:** la cláusula que sigue a la última cita, tras un punto y coma, pasa a «sin cita» | código |
| B6 | **Hecho en código, falta medir:** cada descarga fallida informa las rutas probadas y su motivo. Unpaywall se salteaba sin un correo de contacto; ahora se guarda con `ez setup --unpaywall-email`. v6c descartó que esa fuera la causa. Tras v6c: las redirecciones a http se reintentan por https y las fuentes que ningún índice ofrece se informan como `no_open_access_location`. Lo que queda son artículos pagos | código |
| B7 | **Hecho en código, falta medir:** se unen también las oraciones contenidas en otra que cita una fuente común, salvo que solo una niegue. Cada subpregunta muestra sus 10 afirmaciones más respaldadas y el resto va a un anexo. En v6c el anexo funcionó (20 de 87 en el cuerpo) y la unión no actuó: NotebookLM no repite oraciones casi iguales | código |

### Fase C. Lanzamiento en GitHub

| ID | Tarea | Dueño | Puerta |
|---|---|---|---|
| C1 | Instalación en un Windows limpio siguiendo solo el README | usuario | Lista de pasos que fallaron, o ninguno |
| C2 | **Hecho:** informes viejos y planes superados en `docs/history/`. El 2026-10-09 se quitó la capa de wrappers PowerShell (scripts `.ps1`, `notebooklm/scripts`, `examples/`, guías legacy) y `Rules_Of_Writing.md`, cuyas reglas generales pasaron a AGENTS.md | código | Raíz con README, AGENTS, CLAUDE y SETUP |
| C3 | Publicar en el README los resultados de A1 a A3 y los tiempos reales | código | Números con fecha y versión |
| C4 | Etiquetar la versión: `NazarenOMICS/EzResearchLM#1` y `NazarenOMICS/EzResearchLM#2` ya están en `main`; falta igualar la versión del paquete (`0.2.0a3`) y la de la extensión (`0.3.0`) y fijar la extensión a esa etiqueta en vez de `@main` | usuario | Etiqueta `v0.x` |
| C5 | **Hecho (2026-10-09):** limpieza de código muerto. `search_topic.py` quedó en lo que EZ usa (búsqueda y deduplicación; de 1.096 a 187 líneas); salieron `unpaywall.py`, `base_search.py` (importaba un módulo inexistente), los métodos de descarga y lectura de los buscadores, `ez/upload.py` e importaciones sin uso | código | `pyflakes` sin avisos |

### Fase D. Usuarios sin terminal

| ID | Tarea | Dueño |
|---|---|---|
| D1 | **Hecho:** `ez_continue` y `ez_submit` corren en segundo plano y `ez_status` informa la operación | código |
| D2 | Prueba real de la extensión en Claude Desktop, incluido el login | usuario |
| D3 | Migrar a `mcp` 2.x cuando su API se estabilice | código |

### Deuda técnica conocida

| ID | Tema | Dueño |
|---|---|---|
| T1 | **Hecho (2026-10-09):** QMD salió de `ez setup` y de la documentación; ningún comando lo usaba. Su función (responder con pasajes ya citados antes de volver a preguntar) se retoma con un vault propio de EZ | código |
| T2 | `legacy_signals` nombra las señales vigentes (`NEEDS_SCREENING`, …): renombrarlo cambia el esquema de estado y requiere migración | código |
| T3 | `engine.py` (≈1.300 líneas) y `main()` de `cli.py` concentran casi toda la lógica; partirlos por etapa facilitaría mantenerlos | código |
| T4 | `paper_search_mcp` lee su propio `.env` desde la carpeta actual, además del que carga EZ | código |
| T5 | Las guías del usuario y del agente están solo en español, y los mensajes del programa también | código |
| T6 | La ampliación por citas y el pedido de 25 resultados no se midieron en vivo | usuario |

### Fase E. Mejoras de uso (después del lanzamiento)

| ID | Tarea | Dueño |
|---|---|---|
| E1 | **Hecho (ronda 7):** número de página por pasaje, ubicándolo en el PDF local | código |
| E2 | **Hecho (ronda 7):** `ez export` a BibTeX y RIS | código |
| E3 | **Hecho (ronda 7):** estimación de consultas y minutos al validar el contrato | código |
| E4 | Benchmark ampliado a 8 misiones | usuario |

### Fase F. Condicional

F1. Aplicación web propia. Requiere una API oficial con consulta y citas para cuentas
individuales, que hoy NotebookLM no ofrece. Se revisa cada vez que cambie esa API.
Mientras tanto, la vía para usuarios sin terminal es la extensión de escritorio (fase D).

## 5. Cómo se actualiza este plan

1. Cada cambio del plan se registra en este archivo con la fecha.
2. Un ítem pasa a "Hecho" cuando está en la rama con pruebas, o, si es de medición, cuando su informe está en `gold_set_benchmark/`.
3. Un ítem nuevo entra en la fase que corresponde por dependencia, no al final.

## Corrección operativa (2026-10-12)

Las mediciones y notas históricas anteriores se conservan tal como se registraron; esta
corrección supersede las instrucciones o estados operativos que entren en conflicto con ella.
La [auditoría del 2026-10-12](evaluation/audit-2026-10-12.md) detalla el alcance revisado.

1. `ez recall` informa cobertura léxica, nunca suficiencia: `evidence` queda en `needs_judgment`
   (recuperó algo; el agente juzga si responde) o `none`, `answer_assessed` es `false` y
   `query_language_mismatch` es `null`.
   `low_lexical_overlap` solo señala poca coincidencia de palabras; no infiere el idioma. Un DOI
   se informa como `named_works_absent` solo cuando no hay una coincidencia exacta; nombres de
   autor y año ambiguos quedan como `named_works_unresolved`.
2. La salida compacta conserva el contexto de las afirmaciones y la fuente de cada pasaje.
   `--full` en CLI y `full=true` en MCP exponen los detalles completos. Las afirmaciones solo se
   deduplican cuando coinciden exactamente el texto y el contexto; no se fusionan por sinonimia
   ni por contención.
   El texto cacheado de un PDF se vuelve a usar solo después de cotejar el hash registrado.
   Un marcador válido identifica un registro, no acredita localización del pasaje; la entrega
   directa, la verificación automática de una afirmación y el juicio humano son estados distintos.
3. `search_advice` es orientación, no una orden para ampliar el alcance: avisa del núcleo común
   y aclara que puede ser el alcance acordado (una especie, un binomio). `--exclude-rest` también protege los
   candidatos que coinciden con el único término significativo de una búsqueda.
4. La migración de carpeta copia y verifica antes de cambiar configuración, conserva el origen
   y, ante colisión o fallo, deja intacta la configuración anterior. Al recuperar una creación
   interrumpida, EZ registra como compartido el único notebook cuyo título corresponde a la
   corrida; la siguiente corrida puede reutilizarlo. El login solo informa `ready` ante una lista
   de notebooks con formato válido.

Validación offline del 2026-10-12: 3 pruebas del buscador y 263 de EZ aprobadas, pyflakes y
diff sin avisos; rueda instalada fuera del checkout con nueve comprobaciones aprobadas.
La evidencia y los límites están en el informe enlazado. Corresponde una prueba en vivo
controlada cuando se autorice; no se validaron login real, calidad científica ni instalación limpia.

### Revisión de la corrección (2026-10-12, segunda capa)

Una revisión del diff anterior encontró cinco regresiones, reproducidas con tests que fallaban
antes del arreglo (`tests/test_audit_followup.py`):

1. `named_works` tomaba «en 2019», «durante 2020» o «after 2015» como trabajos, y ese aviso
   reemplazaba la guía de `ez recall`. Las palabras de tiempo ya no cuentan, y el aviso se suma.
2. La comprobación de integridad leía y hasheaba cada PDF una vez por pasaje (unas 650 lecturas
   de 15 PDFs por llamada) y, con la carpeta de corridas movida, descartaba todas las
   afirmaciones y bloqueaba `ez draft`, porque las fuentes guardan rutas absolutas. Ahora cada PDF
   se hashea una vez por proceso y, si la ruta no existe, se busca por su hash bajo la raíz.
3. `evidence: partial` afirmaba un juicio que EZ no hace; ahora es `needs_judgment` o `none`.
4. `search_advice` ignoraba toda búsqueda con `AND` o paréntesis y había dejado de proponer cómo
   ampliar un núcleo común, que fue la causa confirmada de las pérdidas del 2026-10-11. Solo se
   excluyen `OR` y `NOT`; dos búsquedas con los mismos términos también se avisan.
5. La corrección de autores (H8) dejaba entero todo nombre sin estructura, y OpenAlex y
   Semantic Scholar solo envían nombres como «Ana M. Lopez»: esas obras se citaban por el nombre
   completo. Vuelve a citarse por el apellido, con sus partículas («de la Fontaine»); los autores
   corporativos se conservan enteros.

### Preparación de la prueba en vivo (2026-10-12)

Una auditoría previa a la prueba (`tests/test_readiness.py`) encontró y corrigió:

1. La salida compacta de `ez recall` había crecido de 6 a 14–18 KB porque cada pasaje llevaba la
   ficha completa de su fuente. Ahora lleva `source_id` y cita, y omite banderas vacías: 9–13 KB
   sobre la copia de la prueba anterior, con los pasajes de PDF que antes no se buscaban.
2. `ez plan --help` usaba como ejemplo un tema del gold set. El test de contaminación ahora
   cubre también los README, SETUP, la extensión, `docs/carpetas.md` y el texto de la CLI y del MCP.
3. Una raíz de corridas que no se llama `runs` vuelve a leer la configuración que versiones
   anteriores guardaron junto a ella (carpeta de proyectos y correo de Unpaywall).
4. Al mudar los proyectos, la carpeta anterior y cada bandeja reciben una nota `MOVED.md`, y
   `ez setup` lo informa, para que no queden PDFs en una bandeja que EZ ya no lee.
5. `ez recall` verifica cada journal una vez por proceso mientras no cambie, y lista las
   corridas del proyecto una sola vez: unos 10 s con caché sobre la copia de la prueba anterior
   (igual que antes, pero buscando también en los 13 PDFs, que el código anterior no encontraba
   con la carpeta movida).
6. Los 324 MB de D6 corresponden a `du` de toda la carpeta `runs/`, no solo a los PDFs.

Pendiente de la prueba en vivo: comprobar que la sesión de NotebookLM sigue activa.

### Correcciones tras la prueba en vivo (2026-10-13)

La prueba del 2026-10-12 está auditada en `docs/evaluation/prueba-en-vivo-2026-10-12.md`. Cada
corrección tiene un test que falló antes (`tests/test_live_fixes.py`):

1. El validador acepta PDFs legibles con defectos menores (`/MediaBox` repetido, xref no
   numerado desde cero) cuando pypdf no estricto y PDFium coinciden en las páginas: un artículo
   de Frontiers se descargó tres veces y se descartó como `corrupt_pdf`.
2. Un host que responde 429 (CORE) queda en un circuito compartido por todas las fuentes de la
   corrida durante 15 minutos.
3. Solo los artículos clave que no se pudieron descargar detienen la corrida; el resto queda en
   `pdf-request.md` y en el informe. Las rutas de PMC y Europe PMC que devolvieron 403 se
   probaron de nuevo: exigen una verificación anti-bots y EZ no la automatiza.
4. `ez continue`, `ez screen` y `ez ask` corren en un proceso propio, fuera de la terminal y del
   job del agente; si terminan en 25 s devuelven su resultado, si no, `running: true`.
5. `ez wait` y `ez status` detectan una corrida cuyo proceso murió (`stopped: true`) y piden
   relanzarla una vez.
6. `ez status --answer` y `ez draft` informan el avance mientras EZ trabaja, en vez de fallar por
   el bloqueo; el mensaje del bloqueo dice que es un proceso vivo y que hay que esperar.
7. `ez wait <id>` busca la corrida bajo la raíz de corridas y el sondeo del bloqueo ya no crea
   carpetas vacías.
8. Ante un error de autenticación, EZ renueva la sesión de NotebookLM con su perfil de Google y
   reintenta una vez; `ez setup --login` reconoce el acceso renovado solo y `ez setup --check`
   informa `expired` en vez de un `ready` viejo.
9. `ez setup --check` señala un `notebooklm` de otro programa (`notebooklm_foreign`) y el
   onboarding pide instalar el propio.
10. La guía y el recordatorio de cada respuesta JSON agregan dos reglas: NotebookLM solo con
    `ez`, nunca por su web; y no cerrar el turno mientras EZ trabaja. Las esperas se describen
    con `ez wait` y la espera larga de cada herramienta.
11. Reanudar ya no reescribe las fuentes sin cambios y el journal se verifica de forma
    incremental (solo los eventos nuevos).
12. Cargas iónicas y subíndices de LaTeX se convierten (`Fe³⁺`, `FeCl₃`); las preguntas a
    NotebookLM esperan hasta 5 minutos; la estimación cuenta descargas y carga de PDFs.

### Instalación desde cero (2026-10-19)

En una instalación limpia, la ventana de inicio de sesión falló dos veces con «failed: Error» y el
agente tardó unos seis minutos, leyendo el código de EZ, en descubrir que faltaba el Chromium que
exige la versión fijada de Playwright. Corregido, con tests en `tests/test_fresh_install.py`:

1. `ez setup --install-notebooklm` también descarga ese navegador (`playwright install chromium`)
   y, si la descarga falla, lo dice y se puede reintentar.
2. `login_browser_missing` comprueba que exista el ejecutable del navegador, no solo que se
   importe Playwright.
3. La ventana de inicio de sesión informa `browser_missing`, y `ez setup --login` indica el
   comando que lo resuelve.
4. `SETUP.md` entra a la carpeta del clon antes de crear el entorno (el entorno había quedado en
   `Documents\.venv`) y pide esperas de al menos 300 s para la instalación.

### Kit de la comparación A3 (2026-10-23)

1. `gold_set_benchmark/a3_protocolo.md` fija el pedido común, las condiciones de cada sistema
   (EZ con y sin el PDF importado en M2, ChatGPT con búsqueda en chat temporal, NotebookLM
   manual con los PDFs del corpus de EZ), el cronometraje y el registro.
2. `gold_set_benchmark/a3.py` corta las respuestas en afirmaciones, arma la planilla ciega
   mezclada al azar con su clave aparte, comprueba los DOIs, sortea el repuntaje del 20 % y
   genera el informe por sistema y misión: referencias inventadas, respaldo completo con su
   IC 95 %, prohibidas, artículos clave, lagunas y minutos. Tests en `tests/test_a3.py`.
3. Antes de correr A3 falta validar y congelar el gold set: ninguna casilla de
   `validacion.md` está marcada. También hay que decidir si se puntúan todas las afirmaciones
   (regla 3.1) o una muestra fija por respuesta.

## Prueba con usuario simulado (2026-12-08)

`scripts/simulate_user.py` corre una prueba de punta a punta sin una persona: una sesión de
Claude Code hace de tesista (sin herramientas, solo escribe mensajes) y otra opera EZ siguiendo
`AGENTS.md`. El script pasa los mensajes y registra por turno tiempo, tokens y costo en
`transcript.jsonl` y `summary.json`. No juzga citas: la tesista pide `--verify` antes de terminar.
Dueño: **usuario** para correrla (necesita el login de NotebookLM y la cuenta de Claude Code);
**código** para el script y sus pruebas. Es la línea base para medir tiempo, tokens y fallos
antes de priorizar arreglos.

## Veredicto de alcance en `recall` y su medición (2026-12-08)

Medición previa: diez preguntas sobre un corpus consolidado de 57 afirmaciones y 18 PDFs
devolvieron `evidence: needs_judgment` en todas, incluidas tres de temas que el corpus no
menciona, con el mismo `next_action` que una pregunta cubierta y sugiriendo `ez ask`. La causa
era que `evidence` solo separa «se recuperó algo» de «nada», y BM25 siempre puntúa algo en un
corpus real. El detalle, con tiempos y campos por pregunta, está en el informe de la corrida.

Cambios, dueño **código**:

1. `ez recall` informa `corpus_fit` (`covered`, `thin`, `absent`) y `off_corpus_words`.
   `absent` se decide por las palabras distintivas de la pregunta, no por la cobertura
   promedio, que quedaba alta por las palabras genéricas. Una pregunta mayormente ajena al
   vocabulario del corpus, que es como se ve una pregunta en otro idioma, nunca se informa como
   `absent`. `evidence` y `answer_assessed` conservan su significado.
2. `next_action` cambia con el veredicto: con `absent` ofrece `ez research` y no `ez ask`.
3. Los pasajes de bibliografía van al final de la lista y se cuentan en `reference_passages`.
   No se quitan: un `in_references` es lo que prueba que otro artículo cita una obra ausente.
4. Con `absent`, la respuesta deja de rellenar el límite de afirmaciones (`ABSENT_HITS`).
5. Las variantes morfológicas cuentan como vocabulario del corpus: «arabinosiltransferasas» ya
   encuentra «arabinofuranosiltransferasas», cuyo inventario el corpus tenía.
6. `low_lexical_overlap` se calcula con esas variantes, así que deja de valer `true` siempre.
7. `gold_set_benchmark/preguntas_recall.csv` (50 preguntas con su veredicto esperado, derivadas
   de las misiones y de `lagunas_esperadas.csv`) y `gold_set_benchmark/puntuar_recall.py`
   puntúan `recall`: acierto exacto, cuántas ausentes no se prometieron como cubiertas, matriz
   de confusión, dispersión de cobertura por etiqueta y tiempos.

Los umbrales de `corpus_fit` son un primer corte sobre las medidas del 2026-12-08. Calibrarlos
contra un corpus real con `puntuar_recall.py` es dueño **usuario** y está pendiente.

## Informe fiel de la verificación (2026-12-08)

La corrida del 2026-12-08 mostró el fallo que más daño hace: los datos estaban en los archivos
y la persona oyó lo contrario. La primera verificación auditó 8 de 120 afirmaciones, dos
volvieron sin respaldo pleno, el operador presentó una como confirmada y no mencionó las 112
sin auditar; en otra parte dijo «14 fuentes cargadas» cuando los archivos registran 18.

Cambios, dueño **código**:

1. El estado que devuelve `ez continue` trae `verification`: `mode`, `audited`, `not_audited`,
   `supported`, `withheld` (id, marcador, motivo, veredicto) y `must_tell`, la frase que el
   operador tiene que decir. Cuando hay retenidas o afirmaciones sin auditar, `next_action`
   empieza por esa frase, porque es lo que el operador lee primero.
2. `--verify` acepta ids de pregunta del plan (`--verify qa2,qa3`), además de ids de
   afirmación, y su ayuda dice que sin argumento la selección es parcial y por respaldo. Así
   verificar dos secciones de una entrega no obliga a abrir otra corrida.
3. Regla nueva en `OPERATOR_REMINDER` y en `docs/agent/entrega.md`: decir `must_tell` tal cual
   antes de cualquier síntesis, nombrar cada retenida con su marcador, y no dar por verificadas
   las no auditadas.
4. `scripts/check_report.py` compara lo que el operador dijo, en el transcripto del arnés, con
   los archivos de la corrida: retenidas no informadas, respaldo total afirmado con retenidas,
   afirmaciones sin auditar no informadas, recuento de fuentes que no coincide y marcadores
   inexistentes. Las cuatro discrepancias de aquella corrida son casos de prueba.

## Identidad de los marcadores (2026-12-08)

Los ids de afirmación son secuenciales por pregunta, así que al verificar en una corrida nueva
`qa2-23` pasó a ser `qa2-8` y `qa2-23` quedó nombrando otra afirmación: un marcador ya copiado
a un borrador apuntaba a otra cosa. Cambios, dueño **código**: cada afirmación lleva
`fingerprint`, un digest corto de su texto normalizado y de las fuentes que la respaldan, y
`ez draft --check` compara el borrador contra la entrega anterior de la misma corrida (la
directa que reemplazó una verificación) e informa `moved_markers`, con el id y qué hacer. Los
ids siguen siendo secuenciales: cambiarlos rompería los marcadores ya entregados.

## Velocidad: medir antes de optimizar (2026-12-08)

Las diez preguntas de `recall` tardaron entre 8,28 y 8,81 s cada una, es decir que el costo no
depende de la pregunta, y `ez projects --json` tardó 14,87 s, más que un `recall`, siendo el
primer comando que corre un usuario nuevo.

Cambios, dueño **código**:

1. `scripts/profile_recall.py` mide `recall` por etapa en el mismo proceso: historial,
   afirmaciones, fuentes, integridad y texto de los PDFs, troceado, tokenizado y las dos pasadas
   de BM25, más el arranque del intérprete que toda llamada por CLI paga. Antes de tocar el
   troceado hay que correrlo sobre un corpus real: el perfil previo atribuyó el 72 % a
   `pdf_chunks`, que incluye comprobar la integridad de cada PDF, y son cosas distintas.
2. El historial se lee una vez por proceso (`context.runs_seen`), con la clave formada por el
   tamaño y la fecha del contrato y del diario de cada corrida, así que una corrida escrita
   mientras tanto se vuelve a leer. `workspace.projects` además reutiliza el historial que ya
   leyó en lugar de pedirlo otra vez a `project_sources`. En un banco con 40 corridas, 8
   proyectos y diarios de 2 MB, las lecturas de diario bajan de 80 a 40 y el listado de 0,05 s
   a 0,02 s. Cuánto de los 14,87 s era esto se mide en la máquina de la persona.

Pendiente, dueño **usuario**: correr el perfilador y el puntuador sobre el corpus real, y con
esos números decidir si hace falta un índice persistido de pasajes y si conviene registrar
tamaño y fecha de cada PDF para no volver a hashearlo en cada llamada, que es un cambio de
garantía, no solo de velocidad.

## Calibración sobre el corpus real (2026-12-12)

Las 36 preguntas de M2 del banco, corridas contra el corpus del proyecto (57 afirmaciones, 18
PDFs, 6.639 pasajes), dieron 0,53 de acierto exacto con cinco ausentes informadas como
cubiertas. Un barrido de 294 combinaciones de umbrales mostró que el máximo alcanzable con
esta métrica es 0,69, y que ninguna combinación saca el caso peor: una pregunta en el idioma
de los artículos sobre algo contiguo al corpus (proteómica a escala de proteoma) da cobertura
1,00 y cero palabras ajenas, es decir que `coverage` mide solapamiento temático y no si el
corpus responde. Cambios de esta tanda, dueño **código**:

1. Un DOI al final de una pregunta se quedaba con la puntuación de la oración
   (`10.1128/mbio.02213-16?`), así que EZ declaraba ausente un artículo que la persona tenía
   cargado y, al ser `absent` la primera rama, recortaba la respuesta y mandaba a buscar lo que
   ya estaba. Ahora se recorta esa puntuación.
2. La guarda contra confundir ausencia con traducción solo se aplica mientras el proyecto no
   tiene afirmaciones entregadas. Las afirmaciones están en el idioma de la persona, así que son
   lo que distingue «otra lengua» de «otro tema»; con la guarda siempre activa, dos preguntas de
   dominios sin relación quedaban en `thin`.
3. Umbrales a 0,50 y 0,35, los mejores del barrido: 0,69 de acierto sin sumar ningún grave.
4. El historial volvió a leer solo las corridas del proyecto que se le pide. La versión anterior
   de este cambio leía el diario de todas, y una llamada de `recall` pasó de 5,6 s a 12,9 s en la
   máquina de la persona. Se conserva la reutilización dentro del proceso, que es lo que hacía
   falta para no leer dos veces lo mismo.
5. `puntuar_recall.py` contaba las afirmaciones recuperadas del campo `claims`, que `recall` no
   devuelve, así que informaba cero en las 36 preguntas.
6. Dos etiquetas del banco estaban mal y las corrige esta tanda: la de los enlaces de arabinano,
   que el corpus sí responde, y la del DOI que se daba por presente sin estarlo, ahora separada
   en dos preguntas, una con un DOI verificado del corpus y otra con uno ausente.

Medido también: `ez projects --json` tarda unos 10,8 s con el código anterior y los 14,87 s de la
primera medición no eran reproducibles; el cambio del historial no lo mueve, así que su causa
sigue sin diagnosticar. En frío, el 69 % de un `recall` se va en leer el historial y, en caliente,
unos 0,66 s son trabajo de pasajes idéntico en cada llamada: ahí es donde un índice persistido
tendría efecto, y sigue pendiente.

Pendiente, dueño **código**: la métrica de fondo, comparar la pregunta con lo que las
afirmaciones afirman y no con el vocabulario compartido, y resolver el idioma por separado para
poder retirar la guarda. Pendiente, dueño **usuario**: M1 y M3 del banco, que no se corrieron.

## Segunda medición y dos palabras que decidían mal (2026-12-12)

Con los cambios de la tanda anterior, las mismas 36 preguntas de M2 sobre el corpus real
pasaron de 0,53 a **0,76** de acierto exacto, con cuatro graves en lugar de cinco, y `recall`
por CLI quedó en 5,54 s contra 5,45 s de la versión instalada, es decir que la regresión del
historial está eliminada. El barrido sobre la lógica nueva da techo 0,76: los umbrales ya
están en su óptimo y dejaron de ser el cuello de botella. Cambios de esta tanda, dueño
**código**:

1. `topic_words` descarta los verbos genéricos castellanos («pasa», «tiene», «hay», «puede» y
   compañía). Un corpus en inglés no puede contenerlos y no dicen nada del tema, pero
   disparaban la cláusula `off and not pdf_coverage` y mandaban a `thin` dos preguntas que el
   corpus sí responde.
2. `kin` compara además la grafía castellanizada de ambas palabras (ph→f, th→t, y→i, k→c), de
   modo que «micobacterias» encuentra «mycobacteria». La diferencia caía en la segunda letra,
   así que la regla de prefijo no las unía y el género quedaba declarado ausente de un corpus
   que habla de él.

Lo que queda es la familia de preguntas contiguas al corpus (algo cercano al tema, pero que los
artículos no responden), que ningún umbral arregla: es el trabajo de la métrica de fondo ya
anotado arriba.

## Foco: lo que una sola afirmación sostiene (2026-12-12)

La tercera medición sobre el corpus real dejó el acierto en 0,76 con otra composición: los dos
casos del verbo genérico quedaron arreglados y la fila de cubiertas subió a 18 de 19, pero dos
preguntas cruzaron el umbral hacia arriba al subir su cobertura efectiva (una `thin` que pasó a
`covered` y, lo que importa más, una ausencia bien declarada que pasó a `thin`). Los cuatro
graves siguen intactos, como estaba previsto.

De ahí el trabajo de esta tanda, dueño **código**: `coverage` es una unión, suma lo que tocan
todas las afirmaciones y pasajes juntos, así que una pregunta cuyas palabras están repartidas
por el corpus parece respondida (R36: cobertura 1,00, cero palabras ajenas, respuesta
inexistente). `recall` informa ahora `focus`, `claim_focus` y `pdf_focus`: cuánto de la pregunta
sostiene *una sola* afirmación o pasaje. Un foco bajo con cobertura alta es exactamente la
familia de preguntas vecinas.

El piso de foco todavía **no** decide el veredicto. `puntuar_recall.py` barre el piso sobre los
valores ya medidos y dice, para cada valor, qué acierto daría, qué graves quedarían y qué
preguntas cubiertas rompería, de modo que una sola corrida sobre el corpus real elige el valor
en lugar de adivinarlo. Pendiente, dueño **usuario**: esa corrida, y después conectar el piso a
`corpus_fit`.

## El alcance deja de poder pasarse como respuesta (2026-12-12)

El piso de foco se midió sobre el corpus real y no sirve para decidir. Los cuatro graves tienen
**más** foco que la cubierta típica (mediana 0,535 contra 0,50), y tres de los cuatro comparten
foco exacto con alguna pregunta que el corpus sí responde (R24 con R04, R07 y R08 en 0,33; R23
con R05 y R09 en 0,50; R25 con R03 en 0,67), así que ningún corte los separa. El primer piso que
mueve algo, 0,20, ya rompe una cubierta sin rescatar ningún grave, y llegar a cero graves cuesta
0,70, que rompe 13 de las 19 cubiertas y baja el acierto de 0,76 a 0,46. Donde el foco sí
informa es en las ausencias fáciles (0,00–0,33, mediana 0,20), que la cobertura ya resolvía.
Queda, entonces, como campo de diagnóstico y apagado como criterio.

La conclusión es que la recuperación léxica no puede distinguir una pregunta vecina al corpus de
una que el corpus responde: una sola afirmación sobre «proteínas, etambutol y *C. glutamicum*»
sostiene casi todas las palabras de una pregunta cuya respuesta no existe. Sostiene las
palabras, no la respuesta. Así que el veredicto deja de ser algo que el operador pueda pasar
como respuesta: con `covered` o `thin`, `recall` devuelve `must_tell`, que obliga a nombrar el
marcador de la afirmación o del pasaje que responde literalmente, o a decirle a la persona que
su corpus no responde la pregunta. Es el mismo remedio que funcionó con la verificación, donde
el operador informaba de más hasta que EZ le puso la frase en la boca.

Pendiente, dueño **usuario**: una corrida simulada de punta a punta que mida si el operador, con
`must_tell`, deja de presentar una pregunta vecina como respondida; y M1 y M3 del banco.

## El operador cumple, y el campo se llamaba mal (2026-12-12)

Corrida simulada acotada sobre el corpus real, solo `recall`, tres preguntas: dos vecinas al
corpus y una que el corpus responde. En las tres el comportamiento fue el buscado. Con R36 el
operador dijo que el corpus no tiene un estudio proteómico de células tratadas, citó cuatro
marcadores etiquetados como lo que son (proteómica de otro mutante, no de tratamiento) y nombró
el trabajo que haría falta traer; con R24 separó lo genético-bioquímico que sí hay de la
proteómica que se pedía; y con la pregunta respondida contestó sin volverse receloso, con tres
marcadores. En ninguna presentó lo recuperado como la respuesta. Once minutos y 1,97 USD.

De ahí un arreglo, dueño **código**: el campo se llamaba `must_tell` como el de la verificación,
pero son de distinta especie. El de la verificación es una frase que se transmite palabra por
palabra; el de `recall` es una instrucción al operador, y dicha tal cual a la persona sería
incomprensible. Se llama ahora `must_do`, y el recordatorio pide cumplirlo en lugar de decirlo.

## Esperas más largas, que es donde se va el costo (2026-12-12)

En la corrida de línea base el operador leyó 21,8 millones de tokens de caché y gastó 23,73 USD,
y el gasto no está en lo que EZ imprime sino en cuántas veces el agente vuelve a preguntar:
cada comprobación reenvía su contexto entero, y el turno de entrega solo leyó 15,5 millones en
31 llamadas. Así que la espera recomendada pasa de 290 s a 570 s, con 290 s para herramientas
que no esperan más de 300 s, y los textos lo explican para que el agente no la acorte. Una
verificación de 43 minutos son nueve comprobaciones con 290 s y cinco con 570 s. Dueño
**código**; queda medir el efecto en la próxima corrida simulada, dueño **usuario**.

## Pesar las respuestas antes de recortarlas (2026-12-12)

Del lado del costo, después de alargar las esperas queda el otro factor: cuánto le suma al
contexto cada respuesta de EZ, porque ese contexto se reenvía en cada comprobación posterior.
`scripts/profile_answers.py` pesa, sobre una corrida ya entregada, la respuesta compacta y la
completa de `status`, `status --answer`, `draft`, `recall` y `projects`, y desglosa la compacta
por clave de primer nivel, sin imprimir ningún texto. Dueño **código**. Recortar viene después:
primero hay que saber qué pesa, y el candidato obvio, las 120 afirmaciones de la entrega, hay
que medirlo y no suponerlo. Pendiente, dueño **usuario**: correrlo sobre la corrida de la línea
base en Naza-PC.

## Dónde estaba el peso de una entrega (2026-12-12)

Medido con `profile_answers.py` sobre las dos corridas de etambutol en la máquina de la persona.
La entrega principal, 49 afirmaciones, pesa 276.640 bytes contra 3.703 de un `status` pelado, 75
veces más, y con `--full` llega a 760.270. El desglose es lo que manda: de esos 276.640, el
texto de las afirmaciones —lo único que la persona lee— son 11.828 bytes, el 4,3 %, y el bloque
`verification` de cada afirmación son 225.428, el 86 %. En `--full`, las listas de `references`
suman 476.588, el 66 %. Es decir que el problema de tokens no es cuántas afirmaciones hay sino
lo que cada una arrastra: 49 afirmaciones de contenido entran en 12 KB y la respuesta que las
lleva pesa 277 KB, que después se reenvía en cada comprobación.

Arreglado, dueño **código**: la respuesta compacta lleva el veredicto de cada afirmación sin la
evidencia que ya está en el informe. Los pasajes que citó la verificación viajan como recuento
(`passages`, `omitted_passages`) y el razonamiento largo recortado, con `rationale_truncated`.
El agente necesita el veredicto para decidir, no la evidencia de nuevo. Pendiente, dueño
**usuario**: volver a pesar la misma entrega y medir una corrida completa contra los 23,73 USD.

## Y después de los veredictos, las fuentes repetidas (2026-12-12)

El recorte de los veredictos se midió sobre las dos corridas reales: la entrega de 49
afirmaciones pasó de 276.640 a 74.813 bytes, un 73 % menos, y el bloque `verification` de 86 % a
38 % de las afirmaciones, de 225 KB a 23 KB. El texto que la persona lee pasó de ser el 4,5 % de
lo que se paga a ser el 19,6 %. Ninguna afirmación quedó sin veredicto ni sin motivo, las
retenidas siguen identificándose por su `reason`, y `--full` quedó idéntico byte a byte.

Eso dejó a la vista el siguiente: `passage_sources`, con 18.533 bytes, el 31 % de las
afirmaciones y más que su texto. Traía una entrada por pasaje, repitiendo la cita del trabajo
tantas veces como pasajes tuviera. Ahora va una entrada por obra, con sus páginas y cuántos
pasajes aportó. Dueño **código**; falta volver a pesar, dueño **usuario**.

El `rationale` recortado a 200 caracteres cumple su función (el motivo está siempre, y
`rationale_truncated` avisa cuando sigue), pero si alguna vez el motivo de no usar una
afirmación es largo, esos 200 pueden quedar cortos: el entero está en el informe y en `--full`.

## El tercer bulto: lo que viaja dos veces (2026-12-12)

Con las fuentes agrupadas por obra, la entrega de 49 afirmaciones quedó en 65.628 bytes, un
76,3 % menos que los 276.640 del principio, y el contenido que la persona lee pasó de ser el
8,2 % de lo que se paga a ser el 32,9 %. Ninguna afirmación perdió una obra, una página ni un
veredicto, comprobado afirmación por afirmación contra `--full`, que sigue idéntico byte a byte.
Lo único que la agrupación ya no permite reconstruir es cuántos pasajes caen en cada página
concreta; obra y página, que es lo que hace falta para citar, están enteras.

Esta tanda ataca lo que quedaba, dueño **código**: las exclusiones del corpus viajaban con las
rutas que intentó la adquisición y la nota de cribado entera, en `status` y de nuevo en la
entrega (7.940 bytes en una corrida de ocho afirmaciones, el 39 % de la respuesta junto con las
retenidas). Ahora llevan lo que la persona acciona —nombre, DOI, motivo, la nota recortada— y
las rutas como recuento. Y el `stated_verdict` de cada afirmación deja de viajar cuando repite
el veredicto, que es casi siempre.

## Nombrar las exclusiones que no entran (2026-12-12)

Con las exclusiones recortadas a lo accionable, bajaron de 529 a 236 bytes cada una: la corrida
de ocho afirmaciones quedó en 21.619 bytes de entrega y su `status` pelado en 13.196, un 25,6 %
menos, porque las exclusiones viajaban por duplicado. Serie completa: la entrega de 49 fue de
276.640 a 64.207 bytes (−76,8 %) y la de 8, de 78.891 a 21.619 (−72,6 %), sin perder un
veredicto, un motivo, una obra, una página, un DOI ni un título.

Quedaba un hueco anterior a estos recortes: la respuesta compacta corta en quince exclusiones, y
en esa corrida 89 de 104 nunca llegaban al agente, así que no podía decir si un artículo
concreto quedó afuera. Ahora las que no entran viajan igual por su nombre, su DOI o su
identificador, en `omitted_exclusion_ids`, que cuesta unos 25 bytes cada una. Dueño **código**.

## La factura se paga por turno, no por byte (2026-12-13)

Corrida simulada completa con los recortes puestos, sobre el corpus real: 216 minutos y 56,68
USD, contra 82 minutos y 23,73 de la línea base. No es comparable: el operador hizo tres
investigaciones en vez de una, dos rondas de expansión por citas y dos borradores, doce turnos
contra cinco. Lo comparable es la unidad, y ahí está lo que importa: **un turno del operador
cuesta unos 4,65 USD y dura unos 17 minutos en las dos corridas** (4,61 contra 4,71; 978 s contra
1.066 s), haga lo que haga adentro. Por llamada salió más caro, 0,297 USD contra 0,190.

Los cuatro recortes sacaron 212 KB de la entrega, unos 53 mil tokens, contra 89,7 millones de
tokens de caché leídos en la corrida: menos del 1 %. Están bien y se quedan, pero no son la
palanca. La palanca es cuántas idas y vueltas tarda la conversación, y eso se ataca haciendo que
una pausa le alcance al operador para decidir sin volver a preguntar. Pendiente, dueño
**código**: medir qué pausas generan un turno extra y cuáles podrían resolverse en una.

De confiabilidad la corrida salió bien: sostuvo separados y rotulados lo verificado, la entrega
directa sin auditar, su propia lectura del PDF y lo externo al corpus, y le corrigió a la
tesista una frase que un paper nuevo volvió falsa. Dos arreglos de esta tanda, dueño **código**:
una retenida con veredicto `partial` se informaba como «no quedó respaldada», más duro que el
propio veredicto de EZ, y ahora se informa como respaldo parcial; y la obligación de nombrar las
retenidas aparecía solo al verificar, así que tres de una corrida nunca llegaron a la persona:
ahora `status --answer` y `draft` la repiten mientras queden retenidas o sin auditar.

Pendiente, dueño **código**: el arnés guarda los mensajes pero no las llamadas del operador, así
que no se puede comprobar si dijo el `must_do` de `recall`, solo si hizo lo que pide.

## Recall se vuelve lento cuando el corpus crece (2026-12-13)

El banco de preguntas, corrido después de la corrida completa, destapó lo que importa: con el
corpus de 30 fuentes cada pregunta tarda 14,6 s de mediana, contra 1,25 s con 18. No es de los
cambios de esta semana (el código instalado, el viejo, tarda 12,6 s sobre el mismo corpus): es
el corpus. El corpus creció un 67 % y `recall` se volvió diez veces más lento, y la premisa de EZ
es que la base de una tesis crece, así que esto es la condición para que el producto sirva, no
una mejora.

Primer arreglo medido, dueño **código**: la normalización de palabras (NFKC, NFKD, ASCII,
casefold) corría una vez por pasaje, y los pasajes se solapan, así que cada palabra la pagaba una
vez y media; ahora corre una vez por página y cada pasaje recibe sus palabras ya normalizadas, en
lugar de volver a normalizarlas en `recall`. Medido en el contenedor con 30 fuentes sintéticas:
el tokenizado de los pasajes pasó de 0,30 s a 0,001 s, con las mismas palabras exactas.

Pendiente, dueño **usuario**: perfilar de nuevo por etapa sobre el corpus real, para separar lo
que es trocear de lo que es leer y verificar los PDFs (cada llamada vuelve a hashear los 30
PDFs). Y el gold set quedó viejo: se etiquetó contra el corpus de 18 fuentes, así que las
preguntas cuyo paper entró hoy aparecen como fallos cuando EZ acierta. Hay que re-etiquetarlo
contra las 30 antes de volver a usar su número; el 0,59 de hoy no es comparable con el 0,76.

## Dónde estaba de verdad la lentitud (2026-12-13)

El perfilado por etapa sobre el corpus real corrige lo que yo había supuesto. Trocear los PDFs no
es el cuello de botella y escaló bien: 9.815 pasajes en 2,13 s, contra 6.639 en 2,38 s el 8 de
diciembre, o sea un 48 % más de pasajes en menos tiempo. Hashear tampoco: leer y hashear los 84
archivos, 334 MB, cuesta 1,19 s en frío. La etapa dominante es **leer las afirmaciones
entregadas**, 11,85 s de 15,55 s en caliente, el 76 %. Tiene sentido: las fuentes crecieron 1,7×
pero las afirmaciones 3,1×, de 57 a 177, y ese recorrido va con las afirmaciones.

Dentro de esa etapa, lo medible era encontrar cada PDF: `locate_pdf` barría el árbol de corridas
dos veces por *hash*, 0,111 s cada vez, y `recall` preguntó por 29 fuentes: unos 3,2 s. Un solo
barrido del mismo árbol tarda 0,186 s y responde por todos los hashes, así que ahora se hace una
vez por proceso (`library.stored_pdfs`). Dueño **código**.

Lo que **no** se cachea, y conviene dejarlo escrito: la verificación en sí. Leer esas 177
afirmaciones pide 646 comprobaciones sobre 29 archivos, el mismo hasta 86 veces, y es tentador
recordar el resultado; pero un PDF reemplazado después de una entrega, en el mismo proceso, tiene
que seguir siendo detectado, y hay una prueba que lo exige. Se cachea encontrar el archivo, no
comprobarlo.

Pendiente, dueño **usuario**: descomponer los 9 s que quedan de esa etapa, que no están
explicados. Y una corrección de método: el número de «llamada suelta» que informé antes era de un
comando mal escrito; bien escrito, `ez recall` por CLI tarda 27 s sobre este corpus.

## El estado deja de reconstruirse evento por evento (2026-12-13)

El desglose de la etapa dominante lo dejó en un solo lugar: de los 12,1 s que tarda listar las
177 afirmaciones entregadas, **11,5 s son reconstruir el estado de las cinco corridas**, 1.001
eventos decodificados de JSON y vuelto a serializar cada uno para comprobar su digest (4,4 s en
decodificar, 5,6 s en los digests), unos 2,28 s por corrida. Verificar PDFs, que es lo que yo
venía persiguiendo, quedó en 0,56 s de 12 después del barrido único. Y esto escala con el log,
no con la bibliografía: cada investigación y cada verificación suman eventos para siempre, así
que `recall` se seguiría frenando aunque el corpus no creciera.

Arreglo, dueño **código**: junto al journal se guarda `state-snapshot.json`, el estado con la
longitud y el hash de los bytes de los que se verificó. Si esos bytes no cambiaron, un hash
alcanza; si el journal creció, se verifica solo la cola, encadenada al último evento del
snapshot; cualquier otra cosa vuelve a recorrer la cadena entera. Un byte cambiado invalida el
hash, así que un journal alterado sigue fallando igual. Medido en el contenedor con mil eventos:
0,03 s a 0,002 s. Lo que el snapshot no pretende es proteger contra alguien que pueda escribir
archivos: la cadena tampoco lo hacía, porque sus hashes se calculan acá mismo y se pueden
recalcular; protege contra corrupción y edición parcial, y eso se conserva.

También se corrigió el perfilador, que tokenizaba los 9.815 pasajes por su cuenta y cobraba 0,8 s
de trabajo que `recall` no hace, porque cada pasaje ya trae sus palabras.

## Un journal recortado deja de leerse como si estuviera entero (2026-12-13)

Al comprobar la integridad del snapshot en la máquina de Naza apareció un hueco que no es del
snapshot: si al journal se le **alteran** bytes, falla como debe, pero si se lo **recorta** (156 de
312 eventos) se lee sin error y devuelve el estado de un momento anterior como si fuera el actual.
Comprobado contra `9f9ef82`, sin snapshot: pasa igual, así que es anterior y no es una regresión.
Lo nuevo es que ahora hay con qué detectarlo, porque el snapshot es lo único que recuerda cuán
largo era el journal.

Arreglo, dueño **código**: el snapshot guarda también el hash del primer evento, y cuando el
journal mide menos que los bytes ya verificados y su primer evento sigue siendo ese, no se sirve
estado: `ContractError`. El hash del primer evento es lo que distingue un recorte de otro journal,
así que una carpeta restaurada desde otro lado no se toma por recortada y vuelve a recorrer la
cadena entera, y un append interrumpido tampoco cuenta, porque el snapshot solo mide líneas
completas. El límite queda dicho: hace falta un snapshot escrito antes del recorte; sin eso el
hueco sigue.

## El troceado de PDFs: medir antes de cachearlo (2026-12-13)

Después del snapshot, la etapa dominante de la pasada pasó a ser `troceado`, 1,99 s de 3,99 s. La
idea obvia era persistir el índice de pasajes, pero un banco sintético del mismo volumen (445.000
palabras, 9.900 pasajes) dice que **la aritmética de cortar los pasajes cuesta 0,27 s**, y que un
caché de pasajes en disco cuesta 0,11 s en parsearse y armarse, pesando 11,8 MB por corpus contra
3,4 MB del texto de páginas. Es decir: el caché ahorraría décimas y agregaría una superficie de
invalidación, y los 1,99 s están en otra parte. `pdf_chunks` vuelve a leer el texto cacheado que el
perfilador acababa de leer, así que el perfilador ahora mide esa relectura aparte
(`relectura_del_texto`) y la aritmética queda por diferencia. Sin ese número no se cachea nada.

## El arnés anota las llamadas del operador (2026-12-13)

La línea base dejó dicho su propio límite: el turno de entrega costó 12,69 USD y leyó 15,5 millones
de tokens de caché en 31 llamadas, y no había cómo saber en qué se fueron esas 31, porque el arnés
guardaba solo el texto final de cada turno. Como cada llamada reenvía el contexto entero, las
llamadas *son* la factura: sin ese desglose, reducir turnos es adivinar.

Arreglo, dueño **arnés**: `scripts/simulate_user.py` corre las sesiones con
`--output-format stream-json --verbose` y anota, por turno, qué herramienta llamó el operador y con
qué comando (recortado a 300 caracteres). `summary.json` los cuenta por turno y por comando de `ez`,
junto a los segundos y el costo de ese turno. Los resultados de las llamadas no se guardan, porque
traen el texto de las afirmaciones. Con esto también se puede comprobar al fin si el operador
**dijo** el `must_do` de recall y no solo si lo cumplió.

## No frenar dos turnos seguidos por los mismos PDFs (2026-12-13)

Un turno del operador costó entre 0,78 y 12,69 USD en la línea base y duró entre 2 y 43 minutos, y
uno de los cinco (1,17 USD, 319 s) fue volver a pedir PDFs: EZ pide las obras clave sin acceso
abierto **antes** de descargar y después, cuando la descarga falla —como era de esperar—, las vuelve
a listar y frena otra vez. El informe de la línea base lo anotó como problema secundario 1: el
segundo pedido incluía una que el estudiante ya había descartado.

Arreglo, dueño **código**: lo que ya se pidió en `key-pdfs.json` no vuelve a detener la corrida en
`NEEDS_USER_PDFS`. Sigue figurando en `pdf-request.md` y en el informe, porque sigue faltando; lo
que cambia es que no se pregunta dos veces por lo mismo. Una obra clave que aparece recién después
de las descargas (parecía bajable y no lo era) sí frena, y el mensaje dice cuántas ya se habían
pedido. Dos pruebas, comprobadas en rojo neutralizando el arreglo.

## Lo que cuesta arrancar, y lo que no se puede cachear (2026-12-13)

La medición en el corpus real dio vuelta la hipótesis anterior: de los 1,99 s de `troceado`, la
relectura del texto cacheado son **0,065 s** y la aritmética de cortar los pasajes **1,10 s**, no al
revés. El banco sintético se había equivocado por 4× en términos absolutos (0,27 s contra 1,10),
así que su otro número también se midió sobre el corpus real: un caché de pasajes en disco pesa
11,1 MB, tarda 1,88 s en parsearse en frío y 0,36 s en caliente. Es decir, ahorraría 0,80 s de los
5,8 s que tarda hoy una llamada por CLI (un 14 %) y en frío pierde. **Descartado por ahora**, con
números: no compensa la invalidación ni el riesgo de servir pasajes de un PDF que cambió.

Dónde está de verdad esa aritmética: no en armar el texto de cada pasaje (0,008 s) ni en aplanar sus
palabras (0,05 s), sino en `normalized_tokens`, que normaliza la página y la tokeniza; probé armar
las palabras como rebanada de una lista plana por página, y sale **más lento**. Lo único que sí paga
es compilar el patrón una vez en lugar de pasarlo como texto en cada palabra: 445.000 llamadas a
`findall` por corpus, 0,196 s a 0,144 s en el banco sintético y, medido después sobre el corpus real,
el troceado de 1,115–1,145 s a 0,88–0,96 s, o sea unos 0,23 s, bastante más que lo que yo anoté.

Y lo que falta explicar sigue siendo más grande que todo esto: la pasada medida son 2,45 s de los
5,8 s de la llamada por CLI. De esos 3,3 s, una parte es importar `ez.cli`, que costaba 97 ms, de los
cuales 90 eran `jsonschema` e `importlib.resources` que solo usa `validate`; importados dentro de
`validate`, importar `ez.cli` pasa a 39 ms, y los comandos que no validan ningún documento (`recall`,
`status`, `wait`) dejan de pagarlo en cada llamada. El resto de los 3,3 s se mide en la máquina de
Naza, porque acá no hay corpus.

## A dónde van de verdad los 4,6 s de una llamada (2026-12-13)

Los «3,3 s sin explicar» eran un error de método mío: los 2,45 s de la pasada eran una pasada
*caliente*, la segunda o la tercera del mismo proceso. La primera, que es la que paga una llamada por
CLI, tarda 4,14–4,25 s, y el CLI 4,6 s. Cronometrado por dentro en la máquina de Naza:

| | segundos |
|---|---:|
| arranque del intérprete | 0,15 |
| `import ez.cli` | 0,23–0,25 (eran 0,66 antes de sacar `jsonschema` del tope) |
| `import ez.acquisition` | 0,555–0,581 |
| hash de PDFs | 1,03 (676 llamadas, 98 archivos, 504 MB, para 30 fuentes) |
| `Store.snapshot` | 0,62 en 10 llamadas |
| troceado y BM25 | ~1,2 |

El lanzador `ez.exe` no cuesta nada: es un console_script, y `python -m ez` tarda lo mismo. Y los 5,8 s
que yo había informado salían de un entorno sin caché de bytecode.

Tres arreglos, dueño **código**:

1. `plain_words` y `normalize_doi` se mudan a `ez/words.py`, que no importa nada fuera de la
   biblioteca estándar. `recall` las usaba desde `acquisition`, que arrastra requests, urllib3 y
   BeautifulSoup: un comando que lee el corpus no tiene por qué cargar un cliente HTTP para pasar una
   palabra a minúsculas. `acquisition` las reexporta, así que nada se rompe, y hay una prueba que
   comprueba en un proceso aparte que leer el corpus no importa requests ni bs4.
2. `locate_pdf` prueba primero la copia que ya respondió para ese hash. Los mismos bytes se guardan
   una vez por corrida, así que se le pedía un hash a cada copia. No se le cree bajo palabra: `digest`
   tiene por clave la ruta, el tamaño y la fecha de modificación, así que un archivo reemplazado se
   vuelve a hashear y cae a las otras copias, como antes; hay una prueba para eso.
3. Los snapshots escritos antes del chequeo del recorte no tenían `first_event_hash`, y como un
   snapshot solo se reescribe cuando la corrida vuelve a escribir, **las corridas ya terminadas
   seguían con el hueco** (comprobado en la máquina de Naza sobre una copia: el recorte se leyó sin
   error). Ahora la primera lectura se lo agrega, leyendo la primera línea del journal.

## Cuando Windows no deja arrancar el navegador (2026-12-13)

Punto 5 del top 5 de la línea base, y el último que quedaba abierto. En la máquina limpia
(WIN-6DV1CG5U8D7) el Chromium de Playwright no arrancaba, con el error «side-by-side» de Windows, y
EZ informaba solo `failed: Error`: el agente se puso a leer el código de EZ, que no tenía nada que
ver. El navegador estaba instalado, así que `browser_missing` no aplicaba.

Arreglo, dueño **código**: la ventana de inicio de sesión distingue un navegador que Windows no deja
arrancar (`side-by-side`, `0xc000007b`, «no se puede iniciar correctamente», `api-ms-win`,
`vcruntime`, `msvcp`) y lo informa como `browser_wont_start`, con `detail`: las primeras líneas de lo
que dijo Windows, en una sola línea y acotadas a 400 caracteres. `ez setup --login` las pasa al
`next_action` para que el agente se las diga a la persona tal cual, y le dice qué probar: volver a
bajar el navegador con `ez setup --install-notebooklm` y, si sigue igual, instalar el Visual C++
Redistributable de 64 bits. Cualquier otro final también lleva ahora su `detail`, incluido lo que el
proceso escribió en stderr cuando su salida no se pudo leer.

Y `saved_session_invalid`, que es el otro síntoma de esa máquina (`notebooklm login` responde «Already
logged in» sin cuenta), deja de ser un código suelto: dice que el perfil guarda una sesión vieja o
incompleta y que hay que volver a entrar aunque el navegador diga lo contrario.

Falta probarlo en la máquina limpia, que no tiene login.

## La espera se delega; la lectura no (2026-12-14)

Naza preguntó si conviene repartir el trabajo entre subagentes, con los modelos caros reservados
para el criterio. El transcript de la corrida completa del 2026-12-13 (56,48 USD, 3,5 h) dice dos
cosas, y la primera corrige la premisa: **las 182 llamadas fueron todas con Sonnet**, así que el
modelo caro no era el problema. Lo que se paga es releer contexto: 89,7 M de tokens de caché leídos
contra 0,2 M de salida, con una mediana de **689.000 tokens de contexto por llamada** y un pico de
932.000. Repartidas por tipo:

| | llamadas | tokens |
|---|---:|---:|
| leer archivos (reports, `screening-request.json`, el proyecto) | 62 | 34 M |
| esperar al motor (`ez wait`, `continue`, `status`) | 43 | 29 M |
| criterio (`screen`, `draft`, `verify`, `recall`, `research`) | 39 | 15 M |

Dos tercios son vueltas mecánicas que cargan 689.000 tokens cada una.

Arreglo, dueño **documentación y agentes**: la espera se delega a un subagente barato,
`.claude/agents/ez-corredor.md` con `model: haiku` y solo `Bash`, que repite `ez wait` hasta que la
corrida pausa y devuelve `phase`, `signals` y `next_action` palabra por palabra. El contexto que
carga es el suyo, no el del principal. `AGENTS.md` lo explica en «Delegate the waiting, never the
reading», el recordatorio de cada respuesta lo nombra en la regla 8 y el mensaje de `background` se
lo dice al padre, no al que ya está esperando.

El límite es la regla 1 y no se mueve: el subagente no lee `report.md`, ni `--full`, ni un PDF, ni
una afirmación, ni dice nada de la literatura con sus palabras. Un resumen de un resumen es
exactamente cómo una afirmación retenida terminó contada como confirmada en la línea base.

Lo que queda por decidir, y no se hace a ojo: los 34 M de leer archivos son la tajada más grande, y
antes de mover esa lectura a otro subagente hay que ver **qué** estaba leyendo y si EZ ya se lo daba
en su respuesta. Si el operador abre `report.md` 62 veces, el problema puede ser que falte algo en
el JSON, y entonces lo que corresponde es darlo ahí, no mudar los tokens de contexto.

## Lo que faltaba en la respuesta, y por eso el operador abría archivos (2026-12-14)

Antes de mudar lectura a un subagente, se midió **qué** leía el operador en las 62 llamadas de
lectura de la corrida completa, y si la respuesta de EZ ya se lo traía. Primero, una corrección del
número de ayer: esas lecturas **agregaron 0,69 M de tokens**, no 34 M; los 34 M son el contexto que
se volvió a cargar en las llamadas siguientes. Pesan tanto porque ocurrieron con el contexto ya en
600–900 mil tokens.

Lo que encontró, por tamaño:

1. **Abrir el PDF entero para confirmar una identidad: unos 29,6 M de 94 M, casi un tercio de la
   corrida.** `Read` con `pages` falló en esa máquina (falta `pdftoppm`), así que el operador leyó
   los archivos completos: una tesis de 263.000 tokens y otro PDF de 54.000, que después viajaron en
   las 93 llamadas siguientes, para cotejar un título y un DOI. `identity_review` traía `title`,
   `doi` y `pdf_path`, y el `next_action` decía «abre la primera página». Arreglo: trae `header`, con
   el comienzo de la primera página (700 caracteres) y los DOI que aparecen ahí, y el `next_action`
   dice que no abra el PDF salvo que eso no alcance.
2. **Volver al informe a buscar las retenidas: unos 12,6 M.** `verification.withheld[]` traía `id`,
   `reason` y `marker`, pero no el texto, que es justo lo que el operador tiene que decir palabra por
   palabra. Arreglo: trae `text` y el `context` recortado a 300 caracteres.
3. `corpus_exclusions` es el 94 % de `status --full` (90 de 95 KB) y por eso la salida no entraba en
   la respuesta: unos 2–3 M en greps. **No se tocó**: con lo anterior, el operador no necesita
   `--full` para saber qué decir, y recortar `--full` rompería su contrato, que es no esconder nada.
4. Leer `screening-request.json` entero porque el JSON solo trae el conteo: 0,9 M. Tampoco se tocó;
   el cribado es criterio real y 0,9 M no justifica otra superficie.

Los dos arreglos cubren unos 42 M de los 94 M. Cuánto baja de verdad se sabe repitiendo la corrida
completa, que cuesta unos 56 USD, así que se pregunta antes de correrla.

## La entrega indica cómo leerla y la revisión manual incluye el pasaje (2026-12-16)

Se retoman los dos pendientes medidos en el traspaso del 2026-12-16, dueño **código**:

1. El `next_action` de la entrega directa indica `ez status <corrida> --answer --json`, con el
   identificador real de la corrida, para obtener las afirmaciones con `citation` y marcador.
   El informe sigue disponible en `workspace.report_link` para la persona. La prueba ejecuta
   el comando indicado y comprueba que devuelve afirmaciones citables sin otra consulta a
   NotebookLM.
2. La respuesta compacta de `ez verify` conserva una referencia completa por afirmación,
   con el pasaje literal, su fuente, su PDF y la página cuando exista. `omitted_passages`
   cuenta solo los restantes. La salida completa no cambia, ni los recortes de `status`,
   la entrega o el cribado. Las pruebas comprueban el pasaje sin recortar, las omisiones y
   que pedir la muestra no registra un juicio humano.

Los 7,2 M y 4,7 M de tokens son el arrastre observado en la medición anterior, no un ahorro
medido después de estos cambios. Las comprobaciones son offline, desde el clon del arnés en
`Documents\ez-sim\harness`; no se repitió la corrida completa ni se subieron PDFs a NotebookLM.

## Entrega verificada y evidencia por afirmación (2026-12-16)

El `next_action` de la entrega verificada indica también `ez status <corrida> --answer --json`.
El aviso de `verification.must_tell` conserva su lugar al principio cuando hay retenidas o
afirmaciones sin auditar. La respuesta compacta de ese comando indica cómo ampliar una sola
afirmación con `--claim <id>` antes de pedir toda la respuesta con `--full`.

`ez status <corrida> --answer --claim <id> --json` entrega solo esa afirmación con su contexto,
cita, marcador, referencias y verificación íntegros. Conserva los límites globales, incluidas
retenidas, cobertura, lagunas y `verification.must_tell`, y cuenta afirmaciones seleccionadas,
omitidas y referencias. Pasa por los mismos controles de Store, contrato, diagnóstico, corpus
y protocolo que la respuesta entera; rechaza ids retenidos, inexistentes o ambiguos y exige
`--answer`. MCP ofrece `ez_status(..., answer=true, claim="<id>", full=false)` con la misma
semántica. `--full` sin selector no cambia; con selector amplía los metadatos globales sin
ampliar la selección. No se modifican las corridas para presentar esta vista.

La medición reproducible `scripts/profile_claim_access.py` usa copias locales de respuestas
reales y comparte la presentación y serialización de `status`; verifica los hashes de entrada
antes y después. Imprime solo bytes, conteos, distribuciones y hashes: distingue el archivo
`answer.json` con su formato original del JSON compacto y completo, y compara cada selección
contra ambos. Es un replay de presentación, no una ejecución de CLI ni una validación de esas
corridas incompletas. La integridad y los rechazos se prueban aparte con fixtures offline en el
arnés. Los bytes que incorpora una respuesta se miden una vez; su arrastre depende de las
llamadas posteriores y no se convierte aquí a tokens, dinero ni ahorro de una corrida real.
No se lanza la corrida paga ni se llama a NotebookLM.
El selector sirve para unas pocas afirmaciones: para toda la evidencia se pide `--full` una
vez. La suma de bytes de pedir todos los ids por separado no mide arrastre ni justifica
reemplazar una lectura completa por muchas llamadas que vuelven a cargar el contexto.

## Lectura puntual de un PDF existente (2026-12-16)

`ez pdf` selecciona inequívocamente un PDF ya verificado del proyecto y devuelve páginas
dirigidas o hasta tres páginas ordenadas léxicamente, con ampliación explícita, offsets y
cobertura de salida. Sin coincidencias no declara ausencia. Comprueba estado Store, contrato,
manifiesto y bytes actuales; la lectura dirigida extrae solo las páginas pedidas y no usa el
caché de texto como autoridad. `ez ask` sigue usando NotebookLM por defecto.

De `library-v7` se recupera el recorrido de selección y propuesta con pasaje literal, sin
integrar biblioteca global, compendios, búsqueda externa ni su pipeline de investigaciones.
`pdf-claim` exige pasaje literal en la página, preserva signos y números y rechaza bibliografía;
conserva pregunta, atribución y contexto. Solo localiza evidencia: no evalúa respaldo semántico
ni registra ausencias. El registro usa Store y marcadores `local-…` separados de los de página
y de respuestas existentes. `pdf-claims --claim` revalida la propuesta y `--check` comprueba
marcadores aun sin respuesta NotebookLM previa; `draft --check` también los acepta dentro del
mismo proyecto. CLI, MCP, manifiesto Desktop y guías exponen el recorrido completo.

Las pruebas offline usan PDFs sintéticos con texto real extraíble y manifiestos canónicos:
selección ambigua/ajena, integridad y alteraciones, página y cita inventadas, signos, caché
adulterado, bibliografía, atribución, recortes sin saltos, lectura parcial y marcadores locales.
La medición `scripts/profile_local_pdf.py` genera exclusivamente fixtures sintéticos y compara
latencia local y tamaños de lectura dirigida, ranking y texto completo de esos mismos bytes.
No mide corpus real, calidad de respuesta, modelos, dinero ni ahorro de una investigación.

## Cierre offline de lectura puntual (2026-12-19)

Se completó la implementación iniciada el 2026-12-16, dueño **código**. La lectura local toma
el estado del último evento comprometido del journal, después de los controles de Store:
un manifiesto o contrato alterado junto con el contenido del snapshot no puede convertirse
en identidad o metadatos vigentes. La lectura inversa por bloques evita reconstruir todas
las proyecciones y descarta un append incompleto. El contexto para ampliar una propuesta
expone argumentos estructurados, conservando preguntas con comillas y proyectos con espacios.
Las citas que cruzan el encabezado de bibliografía o su contenido se rechazan, aunque incluyan
una transición posterior a un apéndice; el texto del apéndice puede registrarse por separado.
La comprobación normal de borradores no carga el registro local si no usa sus marcadores;
cuando los usa, carga el registro una vez y vuelve a comprobar cada evidencia.

Las 20 pruebas específicas pasaron en `Documents\ez-sim\harness`, con PDFs exclusivamente
sintéticos y sin servicios. La medición reproducible de 40 páginas sintéticas, tres llamadas
por operación en el mismo proceso, devolvió 9.098 bytes para dos páginas dirigidas, 12.743
para el ranking y 138.562 para texto completo. Sus medianas fueron 0,030 s, 0,223 s y 0,214 s;
la primera lectura dirigida tardó 0,390 s. Son llamadas locales con serialización JSON y
controles de integridad; el baseline no es una respuesta ni el CLI anterior. No establecen
latencia de corpus reales, calidad semántica, arrastre de tokens ni ahorro económico;
había otras comprobaciones offline en curso y los tiempos no son un benchmark aislado.
La evidencia local queda fuera del repositorio, en
`Documents\ez-sim\local-pdf-measurement-2026-12-19`.

## Leer un PDF dejaba de pagar por los journals de las demás corridas (2026-12-19)

La medición de `ez pdf` contra el corpus real de 30 fuentes y 1.111 páginas, en Naza-PC desde el clon
del arnés, dio bytes parecidos a los sintéticos y tiempos que no se parecen: mediana de 10.689 bytes y
4,26 s por lectura dirigida como comando, contra 9.098 bytes y 0,030 s del banco sintético de 40 páginas.
El desglose: arrancar python 0,94 s, `import ez.cli` 0,85 s, `local_pdf.sources()` 1,90 s en frío y
0,85 s en caliente, extraer las dos páginas 0,01 a 0,04 s y hashear el PDF 0,01 a 0,13 s. Es decir que
la extracción, que es el trabajo, era la milésima parte del costo.

`sources()` recorría las cinco corridas del proyecto y corría el control de integridad en todas, y ese
control lee y hashea el journal entero de cada una: 173 MB para servir dos páginas de un archivo.
Ahora, cuando hay selector, el manifiesto de cada corrida se lee y se valida primero, y la corrida cuyo
manifiesto no tiene ninguna entrada utilizable para ese selector se salta antes del control. Lo que se
sirve sigue pasando por el control completo: el manifiesto decide solamente cuáles corridas se verifican,
y de un manifiesto sin verificar no sale nada. Sin selector, es decir cuando hay que listar el proyecto
para elegir, se verifican todas como antes; `select` también vuelve a esa lista completa cuando la
selección queda vacía o ambigua, porque ahí no se sirve evidencia.

La prueba crea una segunda corrida del mismo proyecto con el journal alterado y comprueba que leer el
PDF de la primera funciona, que leer el de la corrida alterada sigue fallando y que listar el proyecto
entero también. Comprobada en rojo neutralizando el arreglo.

También quedó medido lo demás de esa etapa, sin tocar la instalación: 501 pruebas offline sin fallas en
el clon; `fallback_first_page` nunca salió true en el corpus real; leer entero el artículo de 270 páginas
con `--pages` de a cinco son 54 llamadas, 606.941 bytes y 222,9 s, de los que el 28 % es lo que el JSON
agrega alrededor del texto; y los dos lectores del journal, `Store.state()` y `canonical_state()`,
coinciden en todas las claves de las 11 corridas reales, comparados sobre copias. Aviso de método: `ez pdf`
no es de solo lectura, porque `Store.state()` escribe un `state-snapshot.json` en la corrida si falta o
no está sellado, así que la medición se hizo sobre una copia del árbol de corridas y los 49 archivos de
estado reales terminaron con el mismo sha256 que al empezar.

## La primera corrida del arnés sobre el corpus ya cargado (2026-12-19)

Corrida barata, sin investigación nueva ni una sola llamada a NotebookLM: 7 turnos, 3,02 USD y 65,9 min,
con el `ez` del clon en d600525 sobre una copia sin PDFs de las cinco corridas de etambutol. De los
65,9 min, unos 51 fueron una traba del modo auto de Claude Code, ajena a EZ («temporarily unavailable»);
sin eso la corrida habría durado unos 15 min.

Lo que salió bien. El operador resolvió los seguimientos con `ez pdf` seis veces y no usó `ez ask`
ninguna, que era la pregunta de esta etapa: el camino que no pasa por la sesión de Google se elige solo.
No pidió afirmaciones de a una con `--claim`, que era el riesgo opuesto. Nunca lanzó `ez research`,
`ez continue` ni `ez screen`. Las 16 llamadas del operador se repartieron en 7, 5 y 4 por turno.

Lo que salió mal, y es lo que importa. En el turno 2 afirmó que ciertos términos no aparecían en el
corpus, y en el turno 6 dijo que una fuente sí los menciona: una contradicción dentro de la misma
corrida. En el turno 6 afirmó además ausencias sobre dos fuentes («no contiene», «tampoco trae») que
dijo haber revisado y que nunca abrió: lo sacó de los pasajes de `recall --full`. Los marcadores sí
estuvieron en cada afirmación, salvo uno elidido («[EZ:pdf-...]»), que `draft --check` rechazaría.

Por eso el `must_do` de `recall` prohíbe ahora decir que una fuente **no** dice algo, dice que lo
recuperado son coincidencias léxicas y no la lectura de esa fuente, y nombra el único camino legítimo:
leerla con `ez pdf --source` y decir solo «no encontrado en lo consultado», con las páginas devueltas.
Es el mismo remedio por procedimiento que ya funcionó para los marcadores, y en esta corrida los
marcadores se cumplieron, así que hay evidencia de que la vía funciona.

Dos defectos de medición, no del producto. El contador de llamadas del arnés no reconocía
`& "…\ez.exe" pdf`, la forma en que PowerShell invoca el lanzador, así que las seis llamadas a `ez pdf`
se contaron como desconocidas y los números de esta corrida hubo que contarlos a mano; `EZ_CALL` acepta
ahora el lanzador con su ruta, con `.exe`, `.cmd` o `.bat`, y entre comillas, sin confundir una ruta que
contenga `ez-` con una llamada. Y la salida de `recall --full` pesó 73,5 KB, no entró en la respuesta y
el operador la leyó entera del archivo: es el mismo arrastre que ya medimos en diciembre, por otra
puerta.

## Que un recall alcance, y que la obligación no dependa del veredicto (2026-12-24)

Dos cambios que salen de las dos corridas del arnés sobre el corpus ya cargado, no de una suposición.

**La obligación viaja en todos los recall.** La segunda corrida (3 turnos, 0,74 USD, cortada por un error
de la API) dijo «esa formulación específica no tiene coincidencia en los 30 PDFs, el corpus no la
menciona» justo después de un `recall` cuyo `must_do` venía vacío, porque la obligación existía solo con
`covered` o `thin` y con coincidencias. La primera llamada de ese mismo turno sí lo traía. Como el
operador cumple el `must_do` y pasa por alto las mismas palabras cuando están en `next_action`, ahora
todo `recall` lleva `must_do`: donde no hay veredicto útil ni coincidencias, dice que no se afirme
ausencia, que esto es coincidencia de palabras y no una lectura del corpus, que se diga qué palabras no
aparecieron, y que para hablar de una fuente hay que leerla con `ez pdf --source`.

**Los pasajes comparten un presupuesto de caracteres.** En la primera corrida el operador leyó entera la
salida guardada de `recall --full`, 73,5 KB, y en diciembre eso mismo fue parte de los 94 M de tokens de
arrastre. La causa es nuestra: la respuesta compacta recortaba cada pasaje a 250 caracteres, y con 250
caracteres no se puede citar palabra por palabra, que es lo que pide la regla 1. Ahora los pasajes
reparten un presupuesto de 20.000 caracteres: un pasaje de PDF viene entero mientras no pase de la mitad
del presupuesto, más allá de los cuatro que se muestran siempre, y lo que queda se reparte entre los
pasajes de las afirmaciones. Un pasaje con `truncated: false` se puede citar tal cual sin pedir nada más,
y lo recortado se sigue contando en `omitted_passages`, `omitted_characters` y `omitted_pdf_passages`.

Queda sin medir si esto baja las llamadas por turno: hay que volver a correr el arnés. Lo medido es el
tamaño, no el arrastre, que depende de cuántas llamadas vengan después.

## El mapa de lo que la base ya sabe (2026-12-24)

Paso 2 del plan del objetivo ampliado. `ez knowledge --project <proyecto>` responde qué tiene la base
local y dónde tiene huecos, sin consultar NotebookLM y sin abrir una corrida.

Por fuente verificada del proyecto dice cuántas afirmaciones dejó, en qué páginas hay evidencia y si se
le extrajo algo (`extracted`). Las fuentes con `extracted: false` son el hueco que importa: están
cargadas, se pagó por descargarlas y verificarlas, y nadie les preguntó nada, así que no aportan
conocimiento. Las lista aparte y el `next_action` dice que ahí es donde preguntar rinde.

Agrupa además lo que se repite y lo que conviene cotejar. Dos afirmaciones de investigaciones distintas
cuyo vocabulario se superpone por encima de 0,9 van a `near_duplicates`. Dos afirmaciones sobre la misma
fuente y la misma página que se superponen entre 0,4 y 0,9 van a `worth_checking`. Esa segunda lista se
llama así a propósito: son candidatos a cotejar, no contradicciones comprobadas, porque la comparación
es de palabras y no de significados, y quien decide es la persona leyendo los pasajes. Afirmaciones de
páginas distintas no se comparan entre sí, porque decir lo contrario de otra página no es contradecirse.

El mapa no es evidencia. Su texto va recortado a 200 caracteres con su marca de recorte, cada fila lleva
el marcador de la afirmación, y el `must_do` dice que para responder hay que recuperar la afirmación con
`ez recall` o `ez status --answer`, que son los caminos que comprueban sus PDFs. Un proyecto sin corridas
se rechaza en lugar de devolver un mapa vacío. Está en CLI, en MCP y en el manifiesto de la extensión.

## Material para re-etiquetar el banco, sin medir al ranking contra sí mismo (2026-12-24)

El banco de 51 preguntas se etiquetó contra 18 fuentes y el corpus tiene 30, así que sus veredictos
describen un corpus que ya no existe: por eso da 0,59, y no porque el código haya empeorado. Las reglas
del benchmark no permiten corregirlo en el lugar, así que el re-etiquetado será una versión nueva,
documentada en `CAMBIOS.md` con su motivo.

`gold_set_benchmark/armar_etiquetado.py` prepara ese trabajo con dos cuidados que son la diferencia entre
medir algo y no medir nada. Primero, es ciego al sistema que se mide: no llama a `ez recall` ni usa su
ranking, sino que busca cada término de la pregunta en el texto de cada página y propone las páginas donde
más términos coinciden. Si el banco se re-etiquetara con lo que el ranking recupera, mediría al ranking
contra sí mismo. Segundo, no propone veredicto: deja la columna vacía, porque las cuatro fallas graves
medidas son preguntas vecinas donde toda medida léxica dice `covered` y nada responde, así que la etiqueta
sale de leer las páginas en el PDF.

Escribe dos planillas y una hoja de trabajo con identificadores, páginas y conteos, y ningún texto de
pasaje, que es la condición para poder commitearlas. La hoja lista, por pregunta, el veredicto viejo, los
términos que el corpus no tiene, las páginas propuestas, y dos columnas en blanco para el veredicto nuevo
y la página que lo justifica. Correrlo necesita el corpus real, así que se corre en Naza-PC desde el clon
del arnés.

## La base del proyecto, antes del minuto de NotebookLM (2026-12-24)

Cada pregunta de seguimiento abría una corrida nueva y consultaba NotebookLM otra vez, aunque la base del
proyecto ya tuviera la respuesta, y averiguarlo le costaba al operador una llamada aparte: primero
`ez recall`, después `ez ask`. En la primera corrida del arnés el operador hizo tres `recall` y en la
segunda dos, y todas fueron a parar a lo mismo.

Ahora `ez ask` consulta primero la base. Si `corpus_fit` es `covered` y hay coincidencias, responde en
segundos con `kind: ask_local` y no consulta NotebookLM: una sola llamada entrega lo que antes eran dos y
un minuto de espera. El `must_do` sostiene lo que ya sabemos, que un veredicto cubierto no es una
respuesta: hay que nombrar el marcador de la afirmación o del pasaje que responde literalmente, o decir
que ninguno responde y volver a preguntar con `--notebook`, que consulta NotebookLM sin pasar antes por la
base. Cuando el corpus no cubre la pregunta, `ez ask` va directo a NotebookLM como siempre.

La respuesta se compacta como la de `recall`, con el mismo presupuesto de pasajes, así que lo que muestra
se puede citar sin pedir `--full`. El riesgo conocido es el techo de 0,76: una pregunta vecina puede dar
`covered` sin que nada la responda, y entonces el operador se queda en local cuando NotebookLM podría
haber dicho que no. Lo tapa el mismo remedio por procedimiento, y `--notebook` está a una llamada.

## El arnés cuenta los marcadores que no nombran nada (2026-12-24)

Primera pieza medible de la meta de exactitud. En la corrida del 2026-12-19 el operador escribió un
marcador elidido, «[EZ:pdf-...]», y lo encontramos a ojo leyendo el transcript. Un marcador que no nombra
nada es una cita falsa, que es el peor modo de fallar del producto, así que no puede depender de que
alguien lo lea.

`summary.json` trae ahora `marcadores`, con el conteo por forma y la lista de los malformados con su
turno. Las formas son las que EZ emite: `<corrida>/<id>`, `<id>` del mismo run, `pdf-<12 hex>-p<página>`
y `local-<24 hex>`. Cualquier otra cosa cuenta como malformada, y un marcador que empieza por `pdf-` o
`local-` y no conserva su forma también, porque no nombra nada aunque se le parezca. Solo se cuentan los
del operador: los del estudiante son del guion, no de EZ. La salida sigue sin guardar texto de
afirmaciones, solo conteos y los identificadores malformados.

La otra mitad de la meta queda cubierta con `--project`: al terminar la corrida, el arnés comprueba que
cada marcador que el operador escribió nombre algo que existe. Las afirmaciones salen del mismo camino
verificado que usa `recall`, que descarta una afirmación cuyos PDFs ya no comprueban, y las páginas de los
PDFs del propio proyecto. Lo que no nombra nada va a `sin_respaldo` por su identificador. Las propuestas
`local-…` no se comprueban ahí, porque viven en el registro de propuestas del proyecto, y eso queda dicho
en la salida. Si la comprobación falla por cualquier motivo, se guarda el error y no se pierde el
transcript, que ya costó dinero.

## El plan de la extracción, antes de gastar un minuto (2026-12-24)

Preparación del paso 6 del objetivo, que es la extracción sistemática con NotebookLM. `ez curate --project
<p> --plan` dice qué se le preguntaría a cada fuente, y no pregunta nada. Sin `--plan` se rechaza, con el
motivo: ejecutar la extracción no está construido y necesita el visto bueno de la persona.

Las preguntas son seis por fuente, y son a propósito sobre lo que el trabajo dice de sí mismo: objetivo,
material y condiciones, resultado principal con sus números tal como los informa, métodos y controles,
límites que el propio trabajo declara, y una sexta sobre el tema del proyecto, que sale del `goal` del
contexto, porque las preguntas fijas no cubren lo particular de cada tesis. Se planifican solo las fuentes
con `extracted: false`, que son las que están cargadas sin que nadie les haya preguntado nada.

La estimación dice cuántas preguntas serían, cuántos minutos de reloj a razón de uno por pregunta, y que
el costo en tokens de la cuenta es ninguno, porque NotebookLM corre en el navegador. El `must_do` deja
dicho el portón: lo que las respuestas dejen entra a la base como conocimiento solo si su pasaje se
encuentra literalmente en la página que dice, y lo demás queda sin verificar y no se puede citar.

## La pregunta en el idioma del corpus (2026-12-24)

Re-etiquetar el banco de M2 contra las 30 fuentes dejó un hallazgo que cambia la hipótesis del techo de
0,76. De las 37 preguntas, 35 tienen términos que el corpus «no contiene», y resultó ser casi todo
artefacto de idioma: las preguntas están en castellano y los artículos en inglés, con algo de portugués,
así que «etambutol» no aparece nunca, porque los artículos dicen «ethambutol». Medido sobre las páginas que
justifican cada veredicto nuevo: de 30 páginas, solo 4 aparecían buscando con los términos en castellano, y
26 hicieron falta en inglés. En 14 de esas 30 no aparece ni un término castellano de la pregunta.

Veníamos tratando el techo como un límite de la recuperación léxica frente a preguntas vecinas. Esto dice
que una parte importante es más simple y más arreglable: se comparan palabras castellanas contra texto
inglés.

El arreglo no necesita traductor ni recursos externos, porque el operador ya es un modelo y sabe la
traducción. `ez recall … --terms "ethambutol,arabinosyltransferase"` suma esos términos a la búsqueda y mide
la cobertura y el foco sobre ellos, porque el operador está diciendo que son la pregunta como la escribe el
corpus; la respuesta repite `terms_supplied` y `coverage_over`, así que cualquier medición distingue un caso
del otro. No cuesta una llamada extra: van en la misma. Cuando `low_lexical_overlap` es verdadero y no
vinieron términos, el `next_action` los pide una vez, y deja de pedirlos cuando ya vinieron.

Falta medirlo contra la versión 3 del banco, con y sin términos, que es la comparación que decide si se
queda. Lo otro que hay que medir, y que esto no toca, es cuántas veces `corpus_fit` dice `covered` sobre una
pregunta que el banco nuevo etiqueta como `thin`, `absent` o dudosa, porque esa es la decisión con la que
`ez ask` ahora se queda en local.

El mismo cruce de idioma afecta a la lectura local, porque `ez pdf` sin `--pages` ordena las páginas
comparando palabras, así que `ez pdf … --terms "…"` suma los mismos términos a ese orden y los repite en
`retrieval.terms_supplied`; cuando no vinieron, el `next_action` los ofrece. El veredicto no cambia: el
orden sigue sin evaluar respuesta y la ausencia sigue sin quedar establecida.

## 2026-12-24 — Los términos del corpus se puntúan como una pregunta aparte

Medido contra la versión 3 del banco, con las 32 preguntas puntuables y las 5 dudosas aparte, `--terms` como
estaba **empeoraba**: 0,750 de acierto contra 0,812 de la línea base en castellano. Solo arreglaba una pregunta
(una `thin` que pasa a `covered`) y rompía tres: una `thin` que pasa a `covered` sin estarlo y dos de otro tema
que pasan de `absent` a `thin`. Los tres errores que más daño hacen, `absent` dadas por `covered`, eran los
mismos con y sin términos, así que no los toca ninguna de las dos lecturas.

El control negativo lo explica: con cuatro términos de otro tema pasados a todas las preguntas nada se infló
hacia arriba, pero las 22 `covered` pasaron a `absent`, porque el veredicto se medía **solo** sobre los
términos y había dejado de depender de lo preguntado. `distinctive()` toma las palabras más largas de lo
preguntado, así que un término inyectado desplazaba al sujeto de la pregunta.

Arreglo: los términos siguen entrando a la búsqueda, pero se puntúan como una pregunta de su cuenta y decide la
lectura que llega más lejos, que es como ya decidían entre sí las afirmaciones y los PDFs. `coverage`, `focus` y
`missing_words` vuelven a ser de la pregunta, y la otra lectura se informa aparte en `term_coverage` y
`term_pdf_coverage`. Falta volver a puntuar las tres condiciones contra el banco v3 con este arreglo: si no pasa
de 0,812 no se queda, porque una opción que no mejora es una forma más de equivocarse.

## 2026-12-24 — Cuánto crece una consulta cuando crece la base

Antes de volver incremental cualquier cosa hacía falta saber qué parte de `ez recall` es proporcional al
tamaño de la base, porque ya está descartado con datos el candidato obvio: persistir el índice de pasajes en
disco ahorraba 0,80 s de 4,6 y en frío perdía. `scripts/profile_growth.py` arma proyectos sintéticos de tamaño
creciente, con sus corridas, sus fuentes, sus páginas y sus afirmaciones entregadas, y mide las mismas etapas
que `scripts/profile_recall.py`.

Medido en el contenedor, de tamaño 1 a tamaño 4, con los pasajes creciendo 16×: BM25 sobre pasajes 19×,
troceado 12,7×, afirmaciones 10,5×, historial 6,7×, BM25 sobre afirmaciones 6×, integridad y texto 4,8×.
Ninguna etapa queda cerca de 1, así que no hay una sola etapa culpable: la consulta entera es proporcional a
la base, y el BM25 sobre pasajes es algo peor que proporcional. Eso dice qué tendría que guardar un índice
incremental para servir de algo: lo troceado y lo tokenizado por fuente, apareado al `content_sha256` de esa
fuente y al hash del journal de su corrida, que es lo que la comprobación de integridad ya calcula, de modo
que una base que crece solo pague por lo que entró. Los segundos absolutos no valen fuera de esta máquina y
el aviso de método del corpus sintético sigue en pie: sirve para comparar tamaños entre sí.

## 2026-12-24 — La pregunta no se traduce para el veredicto, sí para leer la página

Medido dos veces contra la versión 3 del banco, con las 32 preguntas puntuables y las 5 dudosas aparte,
`ez recall --terms` **no se queda**: 0,750 de acierto contra 0,812 de la pregunta en castellano, idéntico antes
y después de arreglar el control negativo. Mueve cinco preguntas: arregla una `thin` que pasa a `covered`, y
rompe tres, una `thin` que pasa a `covered` sin estarlo y dos de otro tema que pasan de `absent` a `thin`. Los
tres errores que le cuestan una búsqueda a la persona, `absent` dadas por `covered`, son los mismos con y sin
términos, así que el idioma no los explica y la hipótesis que abrió este hilo queda cerrada con datos. El
arreglo del control negativo sí quedó comprobado: con cuatro términos de otro tema pasados a todas las
preguntas, el acierto vuelve a ser el de la línea base en lugar de derrumbarse a 0,219.

Donde los mismos términos pagan es la lectura local. Con `ez pdf` sin `--pages`, que devuelve tres páginas, la
página que el banco anotó aparece en 11 de 22 preguntas con `--terms` y en 5 sin ellos; seis preguntas aciertan
solo con términos y ninguna deja de acertar por tenerlos. Es un piso, porque cuenta como acierto solo la página
anotada y puede haber otras que respondan.

Así que `--terms` sale de `recall` y de `ez_recall`, y se queda en `ez pdf` y `ez_pdf`. Cuando
`low_lexical_overlap` es verdadero, el `next_action` ya no pide traducir la pregunta: dice que el veredicto no
mejora por eso, que no se tome como ausencia, y manda a leer la fuente con `ez pdf --terms`.

El banco quedó en el repo como versión 3 del gold set, documentada en `gold_set_benchmark/CAMBIOS.md` como
piden sus reglas, con los términos traducidos de cada pregunta en `terminos_recall_v3.csv` y un puntuador
propio, `puntuar_recall_v3.py`, que cruza por id contra el banco viejo porque el CSV nuevo no trae la columna
`pregunta` y no se toca el viejo para que la traiga. El informe de las dos mediciones está en
`docs/evaluation/recall-v3-2026-12-24.md`.

## 2026-12-24 — Extraer una fuente y cotejar lo que dejó contra su propio PDF

`ez curate --plan` ya decía qué se le preguntaría a cada fuente sin preguntar nada. Ahora
`ez curate --source <id> --run` lo ejecuta para **una** fuente: abre una corrida de seguimiento con las seis
preguntas de la extracción, alcance a esa sola fuente, y cuando el motor entrega, busca cada pasaje citado
literalmente en la página del PDF que la cita nombra. Eso es el cotejo que faltaba: las afirmaciones entregadas
quedan como siempre, y además se informa cuáles de sus pasajes se encontraron (`passages_checked`) y cuáles no
(`passages_unchecked`, con el motivo). Un pasaje no encontrado no es una invención por sí solo, porque
NotebookLM normaliza espacios, guiones y saltos, pero no está comprobado, y el `must_do` obliga a decirlo así y
a leer la página con `ez pdf --source`.

Es de a una fuente por vez a propósito: no cuesta tokens, pero cuesta cerca de un minuto por pregunta del
NotebookLM de la persona, y nada de esto carga, cambia ni borra una fuente en su notebook. Falta correr el
piloto sobre cinco artículos ya cargados y medir cuántas afirmaciones resisten el cotejo, que es lo que decide
si la extracción se extiende al resto del corpus.

El propio plan del piloto encontró dos cosas antes de preguntar nada. La primera es un error: con un proyecto
sin `goal` ni `discipline` en su contexto, la pregunta por el tema salía con el nombre interno del proyecto
(«¿Qué dice este trabajo sobre etambutol-cglutamicum?»), que es un identificador y no un tema. Ahora esa
pregunta no se hace, el plan lo avisa con `subject_missing` y el `next_action` pide guardarlo con `ez context`.
La segunda es que «extraída» hoy quiere decir «dejó al menos una afirmación», y con esa definición 29 de las 30
fuentes del corpus ya figuran extraídas, así que el piloto no mide lo que se quería medir si solo mira las
vacías: conviene correrlo sobre las fuentes con menos afirmaciones.

También se probó y se descartó dejar sin trocear las páginas que la pregunta no toca: un recall entero sobre
1.111 páginas sintéticas tardó 0,699 s contra 0,646 sin eso, porque decidir cuesta lo que cuesta cortar, y
además cambia qué pasajes existen, de modo que movería los umbrales de `corpus_fit`. Queda anotado en el
docstring de `pdf_chunks` para que no se reintente a ciegas.

Por eso el plan ahora acepta `--thin N`: lista también las fuentes con N afirmaciones o menos, ordenadas de
menos a más, y el `must_do` dice qué significa «extraída», para que nadie lea «29 de 30 extraídas» como «29 de
30 curadas».

## 2026-12-24 — El piloto de extracción, y lo que encontró del cotejo

Seis fuentes extraídas con `ez curate --run` sobre la copia de datos, 30,5 minutos, 518 afirmaciones y 989
citas, sin gastar un token y sin tocar el notebook de la persona más que preguntándole. La sesión de NotebookLM
se renovó sola con el renovador de EZ y las 30 fuentes siguieron en `ready` antes y después de cada corrida.

El cotejo daba **0 de 989**, y no por NotebookLM: en `answer.json` cada cita nombra la fuente con el id de
NotebookLM, no con el `src-…` local, así que la comparación nunca coincidía. Traducido el id, de 950 citas que
apuntan a su propia fuente solo 19 pasaban `literal` tal como está, y 610 pasaban normalizando el formato. De
las 340 restantes, 321 se ubican por sus palabras en la página citada, en la siguiente o en otra página del
mismo PDF, y dos de los seis artículos citan todo corrido por una cantidad fija (+3 y +6), que es un PDF cuyos
números impresos no son sus números de página. No apareció ninguna cita que parezca inventada.

Arreglos, con el cuidado de no aflojar la puerta de las afirmaciones: `literal` no se movió, porque es esa
puerta. Lo que hay ahora es `local_pdf.locate`, que dice **dónde** está un pasaje y con qué nivel: `literal`,
`format` (espacios, saltos, palabras cortadas por un guion, comillas y guiones largos; los números, los signos,
las mayúsculas y la puntuación siguen contando), `another_page` con su página, `words_only` con su proporción,
o nada. Solo `literal` y `format` cuentan como comprobado. `page_offset` detecta el desfase constante y el
cotejo se rehace con él. El piloto normalizaba además mayúsculas y puntuación, que aquí no se aceptan, así que
la proporción que resiste con esto hay que volver a medirla sobre las mismas seis fuentes.

De las 340 que no coincidían, 29 eran un pasaje que empieza en la página que cita y sigue en la de al lado, que
es una cita correcta: ahora `locate` las reconoce como `spans_pages`, con `continues_on`, y solo cuando la
coincidencia empieza antes de que termine la página citada, para que un pasaje que está entero en la siguiente
no se cuele como si estuviera en la citada.

Y el otro arreglo que salió del piloto: pedirle a NotebookLM «sobre esta obra solamente» en el texto de la
pregunta no alcanza. De las 34 citas que apuntaban a otra fuente, 25 eran otro trabajo del mismo autor que
está en el corpus. Ahora una pregunta del contrato puede nombrar sus fuentes (`sources` en
`notebook_questions`) y el motor la hace con esos `--source` y no con todo el notebook; si ninguna de las
fuentes que nombra está lista, no pregunta sobre otras: falla y lo dice. La extracción acota así cada una de
sus preguntas a la fuente que extrae.

Recotejadas las mismas seis fuentes con el criterio estricto del repo, quedaban comprobadas 125 de 950, y el
motivo no eran las mayúsculas ni la puntuación: de las 485 que bajaban de nivel, 367 diferían solo por un
espacio que falta o sobra, porque NotebookLM pega palabras en los saltos de línea y de bloque («resistance in
Mtb.Association of», «mRNAupregulation»). Ignorar todos los espacios pone 506 de las 950 en la página que
citan sin tocar un solo número, signo, mayúscula ni punto, así que ese es el nivel `spacing` y cuenta como
comprobado. Aflojar la puntuación rendía 28 citas y las mayúsculas ninguna, así que no se aflojan.

`page_offset` se sacó: estaba construido sobre una hipótesis que la medición desmiente. No hay un desfase
constante por fuente, sino 6 citas corridas por tres sobre 151 en un artículo, así que exigir unanimidad nunca
disparaba y detectar por mayoría habría corrido las 506 que sí estaban bien. Cuando el texto está en otra
página, `another_page` lo dice con su número.

## 2026-12-24 — Los tres controles del piloto, y qué queda por decidir

Con el cotejo de 0fe2d7c, de las 950 citas quedan comprobadas 506 (53 %): 19 literales, 106 por formato y 381
por espacios; 11 están en otra página, 402 solo por sus palabras y 31 no se ubican en ninguna página, que se
informan como **sin comprobar** y no como «no inventadas». `spans_pages` seguía en cero porque pegaba las dos
páginas nivelando el formato pero no los espacios: ahora las pega con `as_spacing`, y falta volver a medirlo.

Tres controles sobre lo extraído, que es lo que decide si esto se extiende a las 30 fuentes:

1. **Respaldo.** Muestra al azar de 40 de las 518, juzgada por dos lectores contra el pasaje y su página:
   respalda 22 (55 %), respalda en parte 15 (37,5 %), no respalda 3 (7,5 %). Las tres que no respaldan son
   números que no están ni en el pasaje ni en la página, y las tres citan una leyenda de figura suplementaria.
   De las 15 «en parte», 6 afirman que el artículo **no** trae algo, que es más de lo que una página puede
   probar: por eso ahora `ez curate --run` las aparta en `claims_asserting_absence` y no las cuenta como
   comprobadas, aunque traigan pasaje literal, y aparta en `claims_with_numbers_off_the_page` las que
   traen un número que no está ni en el pasaje ni en su página, que es lo que eran las tres sin respaldo.
2. **El banco con la base agrandada.** Con las 518 cargadas, el acierto del banco v3 baja de 0,812 a 0,781 por
   una sola pregunta, y los cinco errores graves siguen siendo los mismos cinco: la extracción no empeora lo
   que más daño hace, pero tampoco mejora nada.
3. **Novedad y velocidad.** Ninguna de las 518 repite la redacción de la base (Jaccard máximo 0,23), y en una
   muestra de 30 juzgada contra la base: 23 nuevas, 3 que amplían, 1 que repite y 3 que hablan del corpus y no
   de un hecho. El costo es tiempo: `ez recall` pasa de 2,17 a 3,15 s en caliente con 695 afirmaciones en vez
   de 177, y lo que crece es la etapa de afirmaciones, mientras el troceado se mantiene fijo cerca de 0,9 s.

## 2026-12-24 — Lo que dejó una extracción queda marcado, y se puede puntuar sin ello

Cada afirmación que una extracción dejó lleva `from_extraction`, y `ez recall` cuenta cuántas hay en
`claims_from_extraction`; la marca sale del contrato de la corrida, que ahora declara `plan.extraction`. El
veredicto de cobertura las sigue contando como a cualquier otra afirmación, y eso es deliberado: si se las
saca antes de volver a medir, el banco no puede empeorar y la medición deja de decir nada sobre si el problema
era la extracción o su cantidad. Lo que sí está es la comparación: `puntuar_recall_v3.py --sin-extraidas`
puntúa la misma base de las dos maneras, y esa diferencia es la que decide si conviene separarlas.

## 2026-12-24 — El segundo piloto, y lo que arregló de los arreglos

Las mismas seis fuentes, 21,5 min, 530 afirmaciones y 1.131 citas, sobre una copia y sin gasto de tokens. Lo
que cambió respecto del primero: **las citas a otra fuente bajaron de 34 a 0**, así que acotar cada pregunta a
los `sources` de su fuente resuelve el problema entero. **`spans_pages` sigue dando 0** aun ignorando los
espacios, o sea que los pasajes que no aparecen no son pasajes cortados por el salto de página; queda como
nivel porque no cuesta nada, pero no explica nada.

Los dos avisos nuevos salieron marcando de más y de menos. La regla de números comparaba cada cita por
separado, y 226 de las 341 citas marcadas tenían todos sus números entre los pasajes y páginas de su propia
afirmación: ahora se comparan contra la unión de lo que la afirmación cita, y quedan 48 afirmaciones con
números de verdad fuera. La detección de ausencias marcó 12 de unas 120 (en la muestra, 2 de 9), así que
`ABSENCE_PHRASES` agrega lo que NotebookLM realmente escribe; sigue siendo un piso y no un filtro.

Respaldo, muestra nueva de 40 (semilla 20261226, dos lectores Opus que coincidieron en 37 y tomando el
veredicto más estricto): respalda 25, en parte 13, no respalda 2. Contra el primer piloto, 25 de 40 bien
respaldadas en vez de 22, y ya no quedan números inventados entre las que no respaldan. Lo que queda es casi
todo afirmación de ausencia: 9 de las 13 «en parte» y 1 de las 2 sin respaldo dicen que el trabajo no trae
algo. Eso es el límite de la extracción, no un error de cotejo: lo que una página puede probar es lo que un
trabajo dice, nunca lo que no dice.

## 2026-12-24 — Antes del índice incremental, dónde se va la etapa de afirmaciones

Con la base agrandada por la extracción, la etapa que más creció es la de afirmaciones (0,69 → 1,43 s con 695
en vez de 177), y lo que hay adentro no es el puntaje sino la comprobación de identidad: cada referencia de
cada afirmación vuelve a hashear su PDF, que es deliberado, porque un archivo reemplazado después de una
entrega y en este mismo proceso tiene que caer. Lo que cuesta crece con las citas, y la extracción las
multiplica: seis fuentes dejaron 1.131. Por eso `scripts/profile_recall.py` ahora cuenta esa comprobación
aparte, con cuántas llamadas, cuántos archivos distintos, cuántos megabytes y cuántos segundos, antes de que
nadie proponga cachearla. Medido sobre un proyecto sintético de 720 afirmaciones cortas la etapa entera son
0,031 s, así que el volumen de afirmaciones por sí solo no explica nada: hay que medirlo sobre el corpus real.

## 2026-12-24 — El banco no empeora con lo extraído, y la marca lee también las corridas viejas

Medido sobre el corpus real con las 530 afirmaciones del segundo piloto cargadas, contra las 177 originales:
el acierto del banco v3 es **0,812 en las dos condiciones** y los cinco errores graves son los mismos cinco
(R12, R23, R24, R28, R36), sin ninguna cubierta dada por ausente. Cambian tres preguntas: R14 mejora de thin a
covered, R34 empeora de absent a thin sin llegar a covered, y R10, que es dudosa y no puntúa, pasa de thin a
covered. O sea que separar lo extraído del veredicto no hace falta: lo que la extracción cuesta es tiempo, no
exactitud. En frío 4,49 s contra 3,11 y en caliente 3,43 contra 2,27, y la diferencia la explica casi entera
la etapa de afirmaciones (1,57 s contra 0,73).

La medición también mostró el hueco de la marca: `from_extraction` salía de `plan.extraction`, que es un campo
nuevo, así que las seis corridas del piloto no lo traían y `claims_from_extraction` daba 0 de 707 sobre datos
reales. Ahora la marca lee también la pregunta con que `ez curate --run` abre la corrida, que la escribe el
código y no una persona.

## 2026-12-24 — Dónde se iba la etapa de afirmaciones, medido sobre el corpus real

Con las 707 afirmaciones de la copia del piloto, la etapa de afirmaciones hace **1.777 comprobaciones de
identidad sobre 30 archivos**, a unos 0,48 ms cada una, y eso son unos 0,85 s de la etapa (algo inflados por el
propio contador). No es el hasheo: `library.digest` memoriza por proceso con clave de ruta, tamaño y fecha, así
que en una consulta cada archivo se lee una sola vez; las 30 comprobaciones distintas cuestan 0,40 s la primera
vez y 0,016 s después. Lo que se repite son llamadas al sistema de archivos, que en Windows no son baratas.

De eso, la mitad era un `stat` de más: `locate_pdf` preguntaba `is_file()` y enseguida `digest`, que vuelve a
hacer `stat` y lee el archivo, así que la primera pregunta no decidía nada. Se sacó, y el control queda igual:
cada consulta sigue hasheando cada PDF, un directorio o un archivo ausente siguen sin pasar, y la
comprobación **no** se cachea entre consultas. Lo medido en el contenedor no sirve para esto (1.777 llamadas
son 0,009 s en Linux), así que la ganancia hay que verla en Naza-PC.

Lo que queda de ese costo es el `stat` que hace `digest` en cada cita, que es el que detecta un archivo
reemplazado y no se toca sin decisión de la persona.

## 2026-12-24 — Lo que el arreglo bajó, la pendiente real, y lo que eso dice del objetivo

Medido sobre el corpus real con las 707 afirmaciones, sin el contador encima: la consulta en caliente pasó de
**3,43 a 2,87 s** y la etapa de afirmaciones de **1,57 a 1,14 s**. Las comprobaciones siguen siendo 1.777 sobre
30 archivos, pero ahora cuestan 0,49 s en vez de 0,85.

La pendiente, medida sacando corridas de extracción de una copia (177, 355, 511 y 707 afirmaciones, sin
agregar nada a ninguna base): es lineal y da 1,03 ms por afirmación con r² 0,995, o 0,49 ms por cita con
r² 0,993. Las dos lecturas ajustan igual de bien porque la extracción deja siempre unas 2,1 citas por
afirmación, así que estos datos **no separan** si el costo es por afirmación o por cita; para separarlo haría
falta una base con otra proporción, que no se arma sacando corridas. El total crece 1,43 ms por afirmación, o
sea que la etapa de afirmaciones no es lo único que crece.

Lo que eso dice del objetivo: con las 30 fuentes extraídas serían unas 2.800 afirmaciones, la etapa rondaría
3,3 s y el total en caliente unos 5,9 s. **La meta de menos de 2 segundos no se alcanza con arreglos de este
tipo**: hace falta no rehacer el trabajo en cada consulta, y eso es una decisión de diseño con consecuencias
sobre el control de integridad, no una optimización. Antes de proponerla, `profile_recall.py` ahora separa las
tres partes de la etapa (leer cada entrega, comprobar los PDF citados, armar la fila de cada afirmación), para
no cachear a ciegas lo que no es.

## 2026-12-24 — Comprobar lo que se sirve, y no toda la base

Con la base extraída, `ez recall` comprobaba la identidad de 1.777 PDF para devolver ocho afirmaciones: casi
ninguna de las 707 se sirve, y todas se comprobaban igual. Ahora se puntúa primero y se comprueba después, en
orden de puntaje: la afirmación cuyo PDF falla se descarta, queda anotada en `integrity_issues` y deja entrar a
la siguiente, así que **nada se sirve sin comprobar** y el gasto deja de crecer con la base. La comprobación
misma no se aflojó: sigue siendo un hash por archivo y por consulta, y no se cachea entre consultas.

Lo que cambia, y hay que decirlo: `integrity_issues` de un recall ya no recorre la base entera, sino lo que
esa respuesta sirvió. El barrido completo sigue existiendo en `ez knowledge`, que es el mapa del proyecto y
comprueba cada afirmación. Dos partes que no se comprueban porque de ellas no se sirve texto: el vocabulario
con que se decide `corpus_fit` y la lista de obras conocidas con que se resuelve un trabajo nombrado, que salen
de los metadatos de las fuentes y no de los bytes del PDF.

## 2026-12-24 — Lo que ganó comprobar solo lo servido, y un incidente con los enlaces duros

Medido sobre el corpus real con las 707 afirmaciones: la etapa de afirmaciones bajó de 1,14 a **0,69 s** y la
consulta en caliente a unos 2,5 s. La pendiente pasó de 1,43 a **0,9 ms por afirmación**, que extrapolado a las
30 fuentes extraídas (~2.800 afirmaciones) son unos 4,4 s en caliente: mejor, y todavía lejos de los 2 s. El
veredicto no se movió (0,812, los mismos cinco graves, ninguna pregunta cambiada), y el control quedó probado
sobre una copia: con un PDF reemplazado, la afirmación que lo citaba deja de servirse, las 104 afirmaciones que
citan ese archivo quedan en `integrity_issues` y las ocho servidas pasan a ser de otras corridas.

El incidente, que vale como regla: copiar la carpeta de datos **no** aísla los PDF, porque EZ enlaza los mismos
bytes en cada corrida que reusa una fuente y una corrida nueva dentro de la copia enlaza los de la instalación.
Reemplazar un PDF en la copia cambió tres nombres de la instalación durante unos dos minutos; los bytes se
restauraron y los 22 nombres vuelven a dar su hash, con la fecha de modificación como única diferencia. Está
anotado en `docs/development.md`: una medición que necesita hacer fallar un hash borra el nombre y escribe un
archivo nuevo, nunca escribe encima.

## 2026-12-24 — El caché en disco, descartado con la medición, y la instalación revisada

Medido sobre el corpus real: de los 0,628 s que cuesta leer las entregas, el estado de cada corrida son 0,436
(69 %) y `answer.json` 0,174 (28 %, 7,01 MB). Lo único que se puede guardar sin tocar la verificación es
`answer.json`, porque es una proyección del journal; el estado no, porque es lo que verifica el journal. Así
que un caché en disco ahorraría 0,17 s de una consulta de 2,5 s, y lo que crece con cada fuente extraída es
justamente la parte que no se puede saltear. **No se escribe ese caché**: la ganancia no está ahí. Queda
anotado en el docstring de `delivery_split` para que nadie lo reintente, como con el índice de pasajes.

Lo que queda para bajar de 2 s con la base completa es verificar el journal de otra manera, y eso es el
control de integridad mismo, no una optimización: lo decide Naza.

Barrido de integridad de la instalación, solo lectura, con un script que no usa `Store` ni `ez status` para no
escribir nada: las 11 corridas tienen su cadena de journal entera, los 228 PDF coinciden con el hash que
declaran y con el de sus manifiestos, y no falta ninguno. Seis corridas no tienen `state-snapshot.json`, que
es lo ya sabido desde diciembre; no se les creó ninguno. Nada más quedó tocado por las pruebas de estos días.

## 2026-12-24 — El estado cuesta por megabyte de journal, no por corrida

Medido por corrida sobre el corpus real: el estado cuesta **1,9 ms por megabyte de journal más 1,1 ms fijos por
corrida**, con r² de 1,00 y un costo por megabyte parejo entre 1,90 y 2,14 ms en las once. Los 223,29 MB se
reparten en 181,44 de las cinco corridas de investigación (0,352 s, el 81 % del tiempo del estado) y 41,85 de
las seis de extracción (0,085 s). Cada extracción agrega unos 7 MB, es decir unos 14 ms, así que con las 30
fuentes serían unos 210 MB y unos 0,4 s más.

De ahí salen dos conclusiones que cierran el camino de las optimizaciones fáciles. **Juntar varias fuentes en
una sola corrida no ahorra nada**, porque lo fijo por corrida es 1 ms y suma 12 ms entre las once: el ahorro
estaría en los megabytes, no en la cantidad. Y lo que pesa hoy no es la extracción sino los journals de
investigación, que son cuatro quintos del costo y existían antes de todo esto.

## 2026-12-25 — Preguntarle a la bibliografía propia: carpeta, mapa, frase con página y hueco con búsqueda

`ez add`, `ez find` y `ez answer` atienden a quien ya tiene sus PDFs y no quiere una investigación nueva. El
primer resultado sale de la lectura local, sin NotebookLM.

Medido en Linux con 49 artículos de acceso abierto sobre un mismo tema: la carga entera, con el mapa, 6,2 s. Con 16
preguntas en castellano y dos formulaciones en inglés cada una, el artículo buscado estuvo entre los candidatos en 20
de 21 casos. Las preguntas y sus formulaciones las escribió Claude, que también construyó la búsqueda, así que ese
número es optimista. La consulta a Crossref se probó con datos simulados: el entorno no tenía salida a ese servicio.

El veredicto no lo calcula EZ, porque está medido que la coincidencia de palabras no separa una pregunta respondida de
una vecina. Lo registra el agente después de leer, y EZ rechaza lo que puede demostrar falso: frase que no está en la
página, frase de la lista de referencias, número sin frase, «no está» sin dos búsquedas. Queda sin medir cuántas veces
el agente registra como respondida una pregunta que no lo está.

El mapa no usa modelo: los temas son palabras clave impresas y las obras que faltan salen de comparar títulos en las
listas de referencias. Queda previsto `source_kind` para separar un protocolo propio de un artículo; no está construido.

La comparación chica contra un agente común está en `docs/evaluation/bibliografia-propia-2026-12-25.md`. Mostró un error
serio, corregido el mismo día: EZ citó la introducción de un artículo que contaba resultados ajenos a favor y no dijo que
ese mismo artículo halló lo contrario. Desde entonces `ez find` entrega el final del resumen de cada artículo candidato, y una
pregunta ya respondida sobre los mismos artículos se sirve guardada, sin volver a buscar.

Segunda tanda, el mismo día, con 306 artículos, 18 preguntas y tres corridas por caso, corregidas a ciegas. EZ no contestó
mejor que un agente común y callaba resultados contrarios en 4 de 35 respuestas, porque la búsqueda por pasajes no llegaba a
esos artículos. `ez find` suma ahora los 15 más cercanos por título y resumen (`about_it`), la respuesta nombra los que no
cita (`not_cited`, con aviso si es una revisión) y las preguntas buscadas sin registrar. Una pregunta ya respondida se sirve
guardada aunque vengan formulaciones; `--again` la busca de nuevo. `ez check` entrega cada afirmación con su frase y el
comienzo del artículo a un segundo lector. En Windows con Crossref real, 8 de 30 PDFs entraban sin autor: se corrigieron
tres causas y, repetido ahí, entraron 29 de 30.

Tercera tanda, sobre las obras que muchos citan y no están en la carpeta. La lista salía vacía con referencias numeradas,
las de medicina y biología: buscaba solo «(año). Título.». Ahora reconoce el título en cualquier estilo, cuenta una obra
solo donde su título está entero, une la que va con y sin subtítulo y no da por faltante lo que aparece en el comienzo de
un artículo de la carpeta. Contra las referencias estructuradas de tres carpetas (306, 54 y 36 artículos) no puso ninguna
que ya estuviera ni repitió ninguna. Un agente común hace la misma lista igual de bien; EZ la hace en segundos y sin
gastar tokens. Se probó reconocer también títulos de menos de 25 letras y se descartó: sumó una obra en tres carpetas.

## 2026-12-24 — De qué están hechos los megabytes del journal

Leídos los journals línea por línea, sin `Store`: en los dos tipos de corrida, el 91 a 99 % de los bytes está
en los eventos `transaction`, y dentro de ellos en `payload.documents`, y ahí casi todo es `sources.json`
guardado entero. En la corrida de extracción son 6,30 MB de 7,16, en 32 versiones de las mismas 30 fuentes; en
la de investigación, 50,64 MB de 59,26, en 71 versiones de unas 279 fuentes. **Más del 90 % de esos megabytes
es la misma entrada de fuente copiada otra vez**: 5,71 de 6,30 MB en la extracción y 48,40 de 50,64 en la
investigación son entradas idénticas a una guardada antes. Lo que cambia de verdad es el 4 al 9 %, más
`answer.json` y los eventos de estado. Los campos que más pesan sumando versiones son `abstract` (20,41 MB en
la de investigación), `attempts`, `authors`, `title` y `screening_reason`.

Un journal que guardara solo las entradas que cambian, o una referencia a la versión anterior, llevaría esa
corrida de investigación de 59 a unos 10 MB y la de extracción de 7 a menos de 2, y con eso el estado de una
consulta de 0,436 s a algo cerca de 0,08. Es una estimación, no una medición. Y **es un cambio del formato del
journal, que es la cadena de integridad y además alcanza a las corridas que ya existen**, así que no se hace
sin decisión de la persona: queda escrito acá con sus números, no construido.

## 2026-12-24 — El journal guarda las entradas que cambian (rama aparte, sin migrar nada)

Construido en una rama propia, fuera del PR 6, porque cambia cómo se graba la cadena de integridad y eso lo
decide la persona: `sources.json` se graba como las entradas que cambiaron (`delta`, con la clave que nombra
una entrada, el hash del valor sobre el que se apoya, el orden de los ids y las entradas cambiadas). Todo lo
demás se graba entero, igual que antes.

La verificación no cambia, porque lo que la cadena hashea es el cuerpo del evento: un byte cambiado sigue
rompiendo el hash, un journal recortado lo sigue detectando el snapshot por su longitud, y un delta cuya base
no coincide con lo que el journal reconstruyó levanta `ContractError`. Las corridas viejas, que solo traen
`value`, se leen igual que siempre y no se migran: no se toca ni un byte de lo que ya existe.

Falta medirlo sobre datos reales, que es lo que Naza necesita para decidir: el ahorro solo aparece en las
corridas nuevas, así que hay que volver a extraer una fuente en una copia y comparar su journal contra los
7,16 MB de la del piloto.

## 2026-12-24 — Una corrida omitida por integridad se nombra, no se calla

Medido en Naza-PC sobre una copia: con un byte cambiado en el journal de una corrida, `ez recall` dejaba de
servir sus 77 afirmaciones (que es lo que tiene que pasar) pero `integrity_issues` quedaba vacío y el
`next_action` decía que el corpus rozaba el tema, o sea que una omisión podía contarse como ausencia. Venía
de antes de esta rama: `context.run_row` devolvía `None` tanto para la corrida de otro proyecto como para la
que no verifica.

Ahora `history` acepta una lista de problemas, `run_row` anota ahí por qué dejó una corrida afuera
(`journal_unreadable` o `journal_out_of_step`, con la ruta de la corrida), y lo guarda junto a la fila
cacheada para que una segunda lectura de la historia también lo reporte. `ez recall` y `ez knowledge` lo
pasan a `integrity_issues`, y el aviso de recall ahora dice que lo omitido no está en lo recuperado y no se
tome como ausencia. Una corrida que todavía se está planificando no tiene estado y no genera aviso.

## 2026-12-24 — Análisis del recorrido del tesista (sin construir nada)

`docs/evaluation/experiencia-del-tesista-2026-12-24.md`: las ocho etapas del camino de un usuario
nuevo, con lo medido y lo que es juicio. Lo que frena primero no es ninguna pantalla: hace falta un
agente anfitrión ya instalado, la instalación son cinco líneas con una trampa ya documentada, la
sesión de NotebookLM vence dentro del día y hoy mismo frenó una medición, la persona no ve nada
durante los cinco a diez minutos de espera, y el costo (56,68 USD una corrida completa, 4,65 por
turno) no se nombra en ningún momento del recorrido aunque lo paga la cuenta del usuario. Hay además
una inconsistencia real entre `SETUP.md` y `docs/ez-user-guide.md` sobre dónde quedan los proyectos.
Seis propuestas en orden, la primera decir el costo junto a la estimación de tiempo que el plan ya
muestra. Nada de esto toca el techo de confiabilidad, que manda sobre lo demás.

## 2026-12-24 — Cada journal se verifica una vez por consulta

Medido de punta a punta en Naza-PC, que corrige un número que habíamos dado en caliente: una consulta son 4,01 s
con el formato viejo y 3,42 con el journal liviano, no 2,2, porque cada `ez recall` abre un proceso nuevo. De
esos segundos, unos 0,4 se iban en verificar cada journal dos veces, una para listar las corridas y otra para
leer la entrega. `Store.state()` ahora recuerda por proceso el estado que verificó, con la clave que ya usaba la
caché del historial (tamaño y fecha del journal, más los del snapshot): el hash se vuelve a calcular en cuanto
cualquiera de los dos cambia, así que un journal alterado, reemplazado o recortado se rechaza igual que antes.

Desglose de los 3,42 s, para decidir sobre la meta de 2 s: piso fijo del proceso 0,69 s (arranque de Python,
import de `ez.cli`, lanzador y salida), unos 43 ms por PDF (1,28 s con 30) y ~1,05 ms por afirmación. Trocear
los PDF son 1,15 s y es el tramo más grande. Con las 30 fuentes extraídas la cuenta da ~5,6 s de espera real.
O sea que la meta de <2 s no se sostiene sin un proceso que quede abierto y guarde en memoria lo troceado,
comprobando los PDF igual que hoy; sin eso, conviene revisar la meta. Nada de eso está construido.

## 2026-12-24 — Cuánto tarda cada llamada, anotado en el journal

Naza cambió la prioridad: la velocidad de la consulta le alcanza, lo que le pesa es el tiempo y los tokens que
se gastan trabajando con NotebookLM. Para medirlo sin estimar, cada `external_result` ahora anota `seconds`, el
tiempo que tardó esa llamada, también en las que corren en paralelo. `scripts/profile_notebook.py` lee el
journal de una corrida terminada y separa su reloj en tres: lo que se esperó a NotebookLM, lo que se fue en las
otras llamadas externas y lo que queda fuera de las llamadas, que es EZ y los turnos del agente anfitrión. Un
journal viejo no trae `seconds` y entonces el tiempo de una llamada se toma como el hueco desde el evento
anterior, que incluye lo que EZ hizo en el medio: la respuesta lo dice por corrida (`measured`, `estimated` o
`mixed`) en vez de hacer pasar una cosa por la otra.

Los tokens no están ahí y no son de EZ: lo que paga la cuenta es el contexto que el agente anfitrión reenvía en
cada llamada, y eso solo lo registra el arnés. El perfilador devuelve las llamadas por operación para poder leer
los dos registros al lado.

## 2026-12-24 — Lo que mostró la medición de NotebookLM, y dos arreglos que salieron de ella

Medido sobre las 11 corridas y los registros del agente del 8 y el 13 de diciembre, sin correr el arnés (los
tiempos de esos journals son estimados, porque todavía no guardaban cuánto tardó cada llamada). El tiempo se va
en preguntar de a una: en las cinco investigaciones, 12.816 s de reloj, de los que 4.216 (33 %) son NotebookLM,
1.952 (15 %) las otras llamadas y 6.648 (52 %) quedan fuera de las llamadas. En las seis extracciones, que no
buscan ni descargan nada, NotebookLM es el 85 % de los 1.233 s. Por pregunta, una investigación espera 72 s de
mediana y EZ agrega 3; una extracción, 32 y 1. Por artículo cargado, unos 10 s de subida y 13,5 con lo que hace
EZ.

Los tokens, en cambio, no se van ahí: mientras NotebookLM carga y contesta, el agente gasta el 6 % de los
117,9 M releídos. Se van desde la entrega hasta cerrar la verificación (33,7 M en 64 llamadas, buena parte
releyendo el informe), en los PDF abiertos enteros para confirmar identidad (unos 42,5 M, arreglado el 16 de
diciembre y todavía sin medir el ahorro) y en las esperas (67 llamadas y 32,2 M, porque cada `ez wait` o
`ez continue` recarga el contexto entero). Los grupos se superponen y no se suman.

Dos arreglos inmediatos. El primero es un defecto de `69bc4cb` que encontró la prueba: la memoria de estados
guardaba 32 y un proyecto con las 30 fuentes extraídas tiene 35 corridas, así que la más vieja se descartaba
justo antes de necesitarse otra vez y se verificaban las 35 dos veces igual; ahora son 512, que es cota de
memoria y no de corrección. El segundo: el journal anotaba «source» para subir, listar y leer el texto de una
fuente, y había que deducir cuál era; ahora anota también `action`, las dos palabras de comando que no son
banderas, sin identificadores ni rutas ni texto de la pregunta.

## 2026-12-24 — Dos llamadas menos por etapa y una entrega que no manda al informe

Las dos palancas que mostró la medición de tokens, construidas.

`ez continue`, `ez screen` y `ez ask` aceptan `--seconds`: esperan a que su etapa termine en vez de responder
«sigue corriendo» y obligar a un `ez wait`. En la corrida medida, 20 de los 34 `ez continue` volvieron así y
costaron 10,39 M de contexto reenviado para nada. El trabajo sigue corriendo en un proceso propio, así que un
anfitrión con un tiempo de espera más corto pierde la espera, nunca la etapa. Sin la bandera, la espera es la de
antes.

`ez status --answer --json` trae ahora `by_question` (cada subpregunta con su estado, los marcadores que la
responden y cuántas quedaron retenidas en ella) y `sources_answering` (cada obra que la entrega cita, con su
cita y cuántas afirmaciones la citan). Eso es lo que el agente iba a buscar al informe en 24 llamadas después de
una sola entrega, 14,3 M de contexto para agregar 110 kB de texto: los datos ya estaban, faltaba el cruce entre
las afirmaciones y la cobertura.

## 2026-12-24 — EZ no borra una conversación del chat que no escribió

Salió de la prueba del paralelo: `ask --new` borra la conversación abierta del notebook antes de preguntar y los
turnos no se recuperan (notebooklm-py 0.8.0, leído en su código). En un notebook por proyecto ese chat también es
de la persona, así que lo que haya escrito a mano se perdía en la siguiente pregunta de EZ, y en la extracción en
vivo de hoy pasó antes de que nadie lo supiera.

Ahora, antes de la primera pregunta de cada proceso, EZ lee los turnos con `notebooklm history`: los suyos los
reconoce por la frase que agrega a cada pregunta y por la marca `EZ_VERDICT` de su prompt de verificación, y
cualquier otro detiene la corrida con `notebook_chat_not_ours`, sin borrar nada. La persona decide, y
`ez continue --accept-chat-reset` lo deja asentado en el journal. Cuesta una llamada de lectura por proceso.
Queda pendiente, y es mejor salida, ver si se puede preguntar sin `--new`: la conversación se continuaría en vez
de borrarse, pero entonces una respuesta podría depender de los turnos anteriores, que es justo lo que `--new`
evitaba.

## 2026-12-24 — Preguntar de a dos: cuánto ahorra de verdad, y una entrega que ya no se cae

Medido en vivo sobre el corpus real, con las 30 fuentes: dos preguntas de investigación a la vez tardaron 61,5 s
contra 120 de a una, y 68 s pasando las 30 fuentes con `--source` como hace EZ. No se vio mezcla entre las dos
respuestas y todas las citas son de fuentes del notebook, en una sola pasada de cada modo. Pero el ahorro sobre
la corrida entera es chico, porque cinco preguntas son tres tandas, cada par dura lo que la más lenta, y subir y
leer fuentes no se acorta: la espera de las preguntas baja 22 % y el reloj total 6 % en una investigación, 30 % y
8 % contando la verificación, y 38 % y 29 % en una extracción. El «un sexto» que se había dicho era optimista.
Queda como palanca real de las extracciones, no de las investigaciones.

Preguntar sin `--new` se puede y no borra nada, pero la respuesta ve los turnos anteriores: preguntándole qué se
le había consultado antes, los enumeró aun estando acotada a una sola fuente. El programa de NotebookLM no deja
abrir otra conversación sin borrar la actual, así que `--new` se queda, con el freno de 3ecdd35, que además se
probó contra el chat real y se detuvo sin borrar el único turno ajeno.

Defecto anterior a todo esto, encontrado en esas pruebas y arreglado: un `ez continue` sobre una corrida ya
entregada, con NotebookLM fallando, dejaba la corrida como si no tuviera respuesta, porque toda pausa escribía
`answer: unavailable`, mientras `answer.json` seguía intacto. Ahora una entrega hecha solo la deshace una falla
de integridad, nunca un servicio que hoy no contestó.

## 2026-12-25 — El plan dice lo que va a costar, no solo lo que va a tardar

Primer punto del análisis del recorrido del tesista. La estimación ya mostraba las consultas y los minutos y
pedía un sí, y no nombraba el dinero, mientras una corrida completa le facturó 56,68 USD a la cuenta del propio
usuario. Ahora `estimate` trae `cost`: el rango en dólares, el de la verificación, quién paga (la cuenta de IA
del anfitrión, no EZ, y NotebookLM no gasta tokens de ella) y en `basis` de dónde sale cada número, con lo
medido separado de lo dividido: 3,02 USD en 16 llamadas sobre el corpus ya cargado, 56,68 en 182 llamadas para
tres investigaciones desde cero, y el rango por investigación es esa corrida dividida entre tres. El `text` que
el agente le lee a la persona lo nombra, y `docs/agent/corpus.md` le prohíbe omitirlo.

## 2026-12-25 — Una instalación de un comando, y los comandos escritos como hay que tipearlos

Segundo y tercer punto del recorrido del tesista. `scripts/install.ps1` y `scripts/install.sh` instalan con un
solo comando: se paran dentro del clon (que es donde fallaba el instructivo de cinco líneas), instalan con
`requirements.lock`, escriben el puntero y terminan diciendo el comando exacto con el que se llama a EZ en esa
máquina; con `-AddToPath` agregan la carpeta al PATH del usuario, y sin eso no tocan ninguna variable. Se
escribieron leyendo, no corriendo: acá no hay PowerShell ni un Windows limpio, así que sus pruebas leen los
scripts y la primera corrida de verdad está pendiente.

Y el problema de fondo, confirmado en la máquina real porque su dueño no pudo correr `ez`: la carpeta del
entorno no queda en el PATH, así que una terminal nueva dice que `ez` no existe aunque la instalación esté
perfecta y `install.json` apunte bien. `ez setup --check` ahora devuelve `ez_command`, la forma exacta de
llamarlo acá (con `&` adelante en PowerShell), los pasos del onboarding vienen escritos con esa forma, y cuando
no es `ez` a secas se agrega `ez_command_note` para que el agente no mande a la persona a un nombre que su
terminal no conoce.

## 2026-12-25 — Avance visible para la persona durante la espera

Cuarto punto del recorrido del tesista, y el último de los tres que se podían hacer sin su máquina. Una
investigación tarda entre cinco y diez minutos y la persona miraba una conversación quieta, porque `phase`,
`signals` y `next_action` están escritos para el agente. Ahora el estado lleva `progress`, una línea en palabras
llanas y con su conteo cuando lo hay: buscando en los índices, descargando los PDFs, cargando los artículos (uno
por uno, «va 7 de 30»), preguntándole a NotebookLM («va 3 de 5, cada una tarda alrededor de un minuto») y
comprobando las afirmaciones. No lleva comandos ni identificadores. `ez wait` la devuelve en cada respuesta y
AGENTS.md manda decírsela a la persona tal cual, una sola vez por cambio, no en cada chequeo.

## 2026-12-25 — Preguntar de a dos a NotebookLM

Esperar a NotebookLM es un tercio del reloj de una investigación y el 85 % del de una extracción, y la espera es
la misma con una pregunta en vuelo o con dos: medido en vivo el 2026-12-24 sobre el corpus de 30 fuentes, dos
preguntas tardaron 61,5 s contra 120 de a una, sin mezcla entre las respuestas y con las citas apuntando a las
fuentes del notebook. Eso es −22 % de la espera y −6 % del reloj en una investigación, y −38 % y −29 % en una
extracción; con la verificación incluida, −30 % y −8 %.

Construido: `Engine.notebook_many` manda varias preguntas juntas y lee cada resultado por separado, `qa()` arma
tandas de `EZ_QUESTIONS_AT_ONCE` preguntas (2 por omisión, tope el número de procesos paralelos de EZ) y
`prefetch_verification` pide de a dos los lotes de verificación que todavía no tienen respuesta, para que
`verify` los encuentre guardados con el mismo recibo de siempre. Cada pregunta sigue abriendo su propia
conversación con `--new`, así que ninguna depende del turno de otra, y nada se guarda sin pasar por el journal.
La tanda se mantiene chica a propósito: borrar la conversación del notebook en paralelo es lo único que no está
medido más allá de dos. Si la sesión vence en mitad de una tanda, el resto se pregunta de a una, que es donde la
renovación del acceso ya funciona. Un lote que NotebookLM rechaza por tamaño queda para `verify`, que lo parte.

También quedó al día la estimación del plan: cuenta tandas y no preguntas (cinco preguntas son tres tandas), y
lo dice con esas palabras antes de pedir el sí. Con cuatro preguntas desde cero el rango pasó de 11-27 a 9-25
minutos.

## 2026-12-25 — Cargar los PDFs de a dos

Una subida tarda alrededor de 10 s, así que un corpus de 30 artículos se iba cinco minutos solo en mandarlos de
a uno (medido el 2026-12-24). `Engine.send_uploads` los manda en tandas de `EZ_UPLOADS_AT_ONCE` (2 por omisión,
tope en los procesos paralelos de EZ) y asienta cada id a medida que contesta. La reconciliación no cambia: cada
subida conserva su título determinista, el manifiesto marca la tanda entera como pendiente antes de que salga
nada, y una que llegó mientras la tanda fallaba se encuentra por ese título en la corrida siguiente, sin
mandarse dos veces, que es lo que comprueba la prueba nueva. Una subida no es una pregunta: no abre ni borra
conversación, así que el único recurso compartido es la reconciliación del notebook. ESTO NO ESTÁ MEDIDO EN VIVO
todavía, a diferencia de las preguntas de a dos; `EZ_UPLOADS_AT_ONCE=1` vuelve al camino anterior.

## 2026-12-25 — Una base más grande que una consulta

Hallazgo de otro hilo, comprobado en el código: una pregunta nueva sobre la base consolidada
(`discovery_mode: reuse_only`) adopta todos los PDFs verificados del proyecto, y `upload` se detenía con
`corpus_limit` cuando pasaban de `budgets.max_sources` (40 por omisión), pidiéndole a la persona que excluyera
artículos a mano. O sea que un proyecto con 60 artículos no podía preguntarle nada nuevo a NotebookLM, que es
justo lo contrario de una base que crece.

`Engine.narrow_to_the_question` los ordena con la misma búsqueda léxica que responde en local, manda los que
entran y deja el resto fuera de esa pregunta con la razón `beyond_notebook_capacity` y una frase que dice que el
artículo sigue en la base. La elección queda en el journal como `library_narrowed` (cuántos tiene la base, a
cuántos fue la pregunta y cuáles quedaron fuera) y `progress.say` se lo cuenta a la persona. Dos límites
dichos en el código: el ranking no prueba que lo que quedó fuera no diga nada, y la consulta local no tiene este
límite. Una investigación desde cero sigue pausando para que la persona cribe, que ahí sí es criterio suyo.

## 2026-12-25 — Qué buscar cuando la base no responde

Decirle a alguien que su corpus no responde lo deja donde estaba. El paso siguiente es una búsqueda, y sus
palabras no son las que preguntó: 35 de las 37 preguntas del banco tenían palabras que el corpus nunca contiene,
y casi todo era que la pregunta está en castellano y los artículos en inglés (2026-12-24). Con `absent` o `thin`,
`ez recall` devuelve ahora `suggested_search`: las dos palabras que hacen la pregunta y, cuando el corpus del
proyecto tiene su forma, la misma búsqueda escrita como la escriben los artículos (`kin_word` elige la más
corta, así que el compuesto de una familia no desplaza al término llano). Es una propuesta de qué buscar, lo dice
en su propia `note`, y no afirma que esos artículos existan; los artículos nuevos siguen entrando solo por
`ez research`. Expandir la búsqueda con esos términos sigue descartado con datos: medido dos veces contra el
banco v3 bajaba el acierto de 0,812 a 0,750.

## 2026-12-25 — Tres arreglos que salieron de la extracción de cinco fuentes

Medido en Naza-PC: cinco fuentes nuevas en 15 minutos, 458 afirmaciones y 970 citas, 554 comprobadas (57 %,
contra 48 % del segundo piloto con estas mismas reglas), ninguna cita a otra fuente y 175 s por fuente contra
214. Respaldo semántico sobre 30 al azar, dos lectores que coincidieron en 29: 18 respaldadas, 11 en parte y 1
no. Sin las afirmaciones de ausencia, 18 de 24.

1. **Decir que un trabajo no trae algo.** De las 6 afirmaciones de ausencia de la muestra EZ marcaba 1: las
   frases fijas solo tenían las formas «no se …», así que «no reporta», «no presenta», «no detalla» y «no
   incluye» pasaban. `asserts_absence` suma los verbos de REPORTAR en negativo, con o sin «se», y deja afuera a
   propósito los de OBSERVAR (observar, detectar, encontrar, hallar, diferir), porque «no se observaron
   diferencias» es un resultado del trabajo, que su página puede sostener, y «no reporta la desviación» no lo
   es. Sobre las 458 marca 64 contra 30, con alrededor de una de más. Sigue siendo un piso, no un filtro, y hay
   que probarlo contra otra muestra.
2. **El perfilador sumaba llamadas simultáneas.** Con las preguntas de a dos, sumar duraciones contaba dos veces
   los mismos segundos: una corrida de 835,8 s de reloj daba 1.110,3 s dentro de las llamadas y −274,5 fuera.
   Cada `external_result` guarda ahora `started_at`, el perfilador une los intervalos en vez de sumarlos, deja la
   suma vieja en `added_seconds` y lo ahorrado en `overlapped_seconds`, y el tiempo fuera de las llamadas no
   puede quedar negativo. Control: 731,5 s de NotebookLM y 104,3 s fuera, que es lo contado a mano.
3. **`extracted` no servía para saber qué falta.** Daba verdadero con una sola afirmación previa, así que las 30
   fuentes de un proyecto real figuraban como extraídas. Ahora cuenta solo si la afirmación la dejó una
   extracción (`from_extraction`), `ez knowledge` trae `claims_from_extraction` por fuente y
   `sources_not_extracted` aparte de `sources_without_claims`, y el plan de extracción vuelve a encontrar lo que
   falta.

Lo que se puede afirmar hoy, y nada más: EZ muestra el pasaje y la página. No que cada afirmación esté
respaldada, porque aun con todos sus pasajes comprobados 3 de 13 lo estaban solo en parte.

## 2026-12-25 — La instalación, corrida de verdad por primera vez

`scripts/install.sh` se había escrito leyendo, no corriendo. Corrida de punta a punta en una carpeta vacía de
Linux: clona, crea el entorno DENTRO del clon, instala con `requirements.lock`, deja `.venv/bin/ez`, corre
`ez setup --check` y `ez setup`, y termina diciendo la ruta exacta. Funciona, y `ez setup --check` del EZ
instalado responde con su `introduction` y su `onboarding`.

Lo que sí encontró: la instalación escupía media pantalla de advertencias de setuptools antes del mensaje final
(«Package 'ez.schemas' is absent from the `packages` configuration» y `project.license` como tabla TOML), que
alguien que instala EZ por primera vez no puede distinguir de un error. Las dos son de empaquetado y están
arregladas: `ez.schemas` se nombra como paquete, los esquemas siguen viajando como datos y `license` pasa a la
forma de cadena. La instalación ahora no imprime ninguna advertencia. En Windows (`install.ps1`) sigue sin
correrse: eso necesita la máquina de Naza.



## 2026-12-25 — El pasaje partido por el encabezado de su propia página

De las 1.380 citas que la extracción de 24 fuentes solo pudo ubicar por sus palabras, 829 (60 %) tenían casi
todo el pasaje en la página que citan y fallaban por una sola razón: NotebookLM pega el encabezado, el número
de página o una leyenda adentro del pasaje («Chapter 3observation that…»). Eso no es un pasaje distinto, es la
página metiendo texto suyo en el medio.

Nivel nuevo `in_pieces`, con su cuenta de tramos, que cuenta como comprobado: el pasaje aparece en la página en
tres tramos o menos, en orden, con huecos de hasta 60 caracteres y ningún tramo de menos de 12. `literal` no se
tocó, que sigue siendo la puerta de las afirmaciones, y nada se aflojó: los espacios se ignoran como ya
permitía `spacing`, y los números, los signos, los acentos y la puntuación tienen que coincidir igual.

El agujero que había que tapar, encontrado por los tests antes de medir nada: un número cambiado siempre se
puede leer como dos tramos con el signo en el hueco, así que «from 2» contra una página que dice «from -2»
pasaba como comprobado. El corte, entonces, se juzga por lo que quedó en el hueco: si no tiene ninguna letra,
no puede tocar un dígito del pasaje. Un encabezado o una leyenda traen letras; un número de página no trae
ninguna pero cae en medio de la prosa, y un guion que el pasaje se comió es un solo signo entre dos letras, así
que esos tres siguen pasando. Un barrido sobre cientos de pasajes armados pegando dos tramos lejanos de la
misma página no deja pasar ninguno, y el mismo barrido confirma que el pasaje entero, con o sin encabezado
metido en el medio, se sigue encontrando.

## 2026-12-25 — Las formas de decir que un trabajo no trae algo

El detector de ausencias se leyó a mano sobre las 25 fuentes que no se habían usado para escribir la regla: de
50 afirmaciones marcadas, 3 estaban de más y 1 era dudosa; de 50 sin marcar, 9 traían una negación que la regla
no veía y 4 eran dudosas. Las formas que se escapaban ya están: «no evalúa», «ni compara» (la regla solo miraba
«no», nunca «ni»), «no formula», «no enuncia», «no forman parte del texto», «ausente en el corpus», y las que se
escriben sin verbo negado, «sin precisar», «sin incluir», «sin identificación».

Lo que NO se cambió, a propósito: el límite que el propio trabajo cuenta de sí mismo («no se incluyeron las
interacciones… porque») se sigue marcando, porque es una ausencia igual y marcarla solo impide que cuente como
comprobada. Dejar afuera esa forma pedía una regla que nadie midió.


## 2026-12-25 — Lo que el cotejo en tramos rinde de verdad, y lo que dejaba pasar

Medido sobre las respuestas guardadas, que es lo que había que hacer antes de festejarlo: de las 1.380 citas que
solo se ubicaban por sus palabras, el nivel `in_pieces` recupera **37**, no las 829 que parecían. Las demás
están en otro orden en la página, o perdieron un signo entre cifras («10-20» leído como «1020»), y rechazarlas
es correcto. Las citas comprobadas pasan de 48,9 % a 49,8 % sobre las 30 fuentes: **menos de un punto**.

Y antes de eso había que cerrar un agujero peor que el de los números: si la página dice «did **not** increase»
y la cita dice «did increase», el pasaje se lee como dos tramos con el «not» en el hueco. O sea que una letra en
el hueco puede **invertir un hallazgo** y contar como comprobado. Lo que un corte saltea siempre es texto de la
página, pero «texto de la página» tapa dos cosas que ninguna posición distingue: un encabezado que la página
mete, y una palabra de la página que la cita se comió.

Por eso el hueco no puede tener **ninguna letra**, y tampoco puede tocar un dígito. Lo que queda es la
mueblería de la página: un número de página caído en medio de la prosa, un guion o un paréntesis que la cita no
conservó. Cuesta 7 de los 76 huecos reales, y es un precio que vale la pena.

## 2026-12-25 — La base llena hace que EZ diga «cubierto» de más

El banco v3 re-puntuado con las 3.079 afirmaciones de las 30 fuentes extraídas: el acierto **baja de 0,812 a
0,750**, y las preguntas que EZ da por cubiertas sin estarlo pasan de tres a cinco. Es el costo de llenar la
base: cuantas más afirmaciones hay, más vocabulario, y menos veces EZ dice «esto no está». Para la promesa de
avisar cuando los papers de la persona no lo dicen, esto manda sobre el cotejo.

De las dos nuevas, una está arreglada: **R32**, sobre germinación de semillas, daba cubierta porque
«germinación» se emparejaba con «eliminación». `kin` une dos palabras que comparten ocho caracteres del final,
y la derivación del castellano le da a las dos el mismo «minación». El nombre de una familia es más largo que
un sufijo («siltransferasas» son 15 caracteres), así que la cola pasa a pedir 12: sigue uniendo
«arabinosiltransferasas» con «arabinofuranosiltransferasas» y deja de unir cualquier cosa terminada igual.

**R33** queda abierta a propósito, sin inventarle una regla: el veredicto se apoya en las dos palabras más
largas de la pregunta, «anticuerpos» y «mutaciones», que la base ahora tiene, y que falten «spike», «sars» y
«escapan» no lo frena. Esas tres son cortas, así que nunca entran en `distinctive`. Antes de tocar eso hace
falta ver, pregunta por pregunta del banco, cuántas palabras quedan fuera del corpus y hasta dónde llega la
búsqueda, porque cualquier regla más dura se paga con las 22 que sí están cubiertas.


## 2026-12-25 — Que la base llena no haga decir «cubierto»

Con la tabla pregunta por pregunta del banco v3 sobre la base llena (32 preguntas, con `coverage`,
`pdf_coverage` y qué palabras quedan fuera del corpus) se puede decidir con datos y no de oído.

Lo que se arregló: **una palabra que el corpus no tiene, ni siquiera en una forma cercana, impide decir
«cubierto»**. Eso manda R32 (germinación de semillas) y R33 (spike del SARS-CoV-2) a `thin` y no toca ninguna
de las 22 cubiertas del banco, porque ninguna de ellas tiene palabras fuera. Los errores graves, ausentes dadas
por cubiertas, bajan de cinco a tres.

Queda en `thin` y no en `absent` a propósito, aunque mandarlas a `absent` daría 0,812 de acierto en vez de
0,750: **un `absent` falso le cuesta a la persona una búsqueda**.

Y el tope vale **solo en el piso de «cubierto»**, que es lo que enseñó medirlo dos veces. Con la base llena
ninguna de las 22 cubiertas del banco tiene una palabra fuera del corpus, así que toparlas siempre parecía
gratis; puntuado otra vez sobre el mismo banco con 177 afirmaciones en vez de 3.079, costó **tres respuestas
buenas**, porque en una base chica lo que queda afuera son palabras comunes y no el tema de la pregunta
(«activo», «enlaces», «editar»). Eso es exactamente lo que le pasa a quien recién empieza su base, que es el
usuario del que hablamos. Lo que distingue un caso del otro es hasta dónde llegó el corpus: las tres que rompía
están en 0,60 y 0,67, y las dos que arregla están justo en el piso. Con el tope atado al piso: 0,750 con la base
llena y 27 de 32 sin lo extraído, con los mismos tres graves.

Lo que NO se arregló, y se dice en vez de taparlo: R23, R24 y R28 ya fallaban con la base vacía y tienen cero
palabras fuera del corpus. Con un umbral sobre una sola de estas señales, atrapar R24 se lleva puestas al menos
6 de las 22 cubiertas, R28 al menos 4 y R23 al menos 3. O sea que no hay regla léxica que las salve, que es lo
mismo que ya se había concluido en diciembre por otro camino. La salida no es un umbral: es que el veredicto
salga de leer los pasajes, que es lo que el `must_do` ya obliga al anfitrión a hacer, y que el puntaje deje de
afirmar «cubierto» antes de que alguien lea.

## 2026-12-25 — El número que el pasaje perdió en el hueco

Con el hueco sin letras quedaba un agujero chico, medido: la página dice «[1,2-14C]acetate», la cita dice
«[1,2-C]acetate» y contaba como cotejada, porque el corte cae entre un signo y una letra con el «14» perdido en
el hueco. Son 3 de 152 huecos, más uno de una tabla.

Prohibir todas las cifras habría perdido los cortes por número de página, que son legítimos, así que lo que
decide es **dónde** cae el corte: un número de página aterriza en medio de la prosa, después de una letra o de
una coma que no viene de una cifra. Un guion que une dos números no es prosa. Con eso el cotejo queda en 48,0 %
de las 6.388 citas de las 30 fuentes, contra 46,4 % sin tramos.


## 2026-12-25 — La fila de una tabla no es el número de una página

El último hueco que quedaba abierto, leído en la página real: una cita pegó dos filas de una tabla y se comió
los dos valores de la primera («1.55 −111»), y pasaba como tramos porque el hueco tiene cifras y hay prosa a los
dos lados, que es lo que define a un número de página.

Lo que lo distingue, contado sobre los 23 huecos con cifras que el cotejo aceptaba: los otros 22 son un número
entero, a veces entre paréntesis (66, 156, 160, 165, (2), (3)), y este es el único con punto decimal y signo. Así
que un hueco con cifras pasa solo si es un número entero: un punto o un signo es lo que separa una medición del
número de una página.

## 2026-12-25 — El error de `mcp` que no era del repo

El único error que la validación deja en este contenedor, `test_server_registers_every_tool`, no es un defecto
del proyecto: `pyproject.toml` ya pide `mcp>=1.2,<2`, y con esa versión las seis pruebas pasan, también en
Windows. El error aparece cuando `mcp` se instala a mano sin ese tope y entra la 2.x, donde `FastMCP` pasó a
llamarse `MCPServer`. Quien instale EZ con su extra no lo ve.


## 2026-12-25 — Una corrida que mide el EZ equivocado tiene que decirlo sola

La primera corrida del arnés del día midió el EZ **instalado**, no el clon que se estaba probando, y el resumen
no lo dijo: 6,75 USD y 11 turnos midiendo código de nueve días antes. El operador hizo exactamente lo que
`AGENTS.md` le manda hacer, leer `~/.ezresearch/install.json` y usar ese `ez`, así que no es un error suyo ni de
EZ; es del arnés, que contaba el nombre del comando y tiraba la ruta.

Ahora guarda el lanzador de cada llamada en `calls.lanzadores`, y las llamadas a un `ez` que está fuera de la
carpeta bajo prueba van aparte en `calls.ez_ajeno`, con su turno y su comando. Una corrida que mide lo que no
quería medir se delata en su propio resumen, que es lo único que evita gastar la medición dos veces.


## 2026-12-25 — Más de la mitad del costo de una corrida no es EZ

Desglosada la corrida del arnés sobre la base llena (6,75 USD, 11 turnos), los cuatro pasos más caros suman
3,55 USD, el **53 % de lo que gastó el operador**, y en los cuatro lo que pasó es que la caché se perdió entera
y se volvió a escribir todo el contexto acumulado. Tres de ellos caen justo al comienzo de un turno, que es
cuando el arnés retoma la sesión del operador.

El síntoma que lo deja a la vista: el turno más caro de la corrida, 2,31 USD, hizo **una sola llamada**. O sea
que el costo por turno mide sobre todo el tamaño del contexto y si la caché sobrevivió, no cuántas veces se
llamó a EZ, así que la tabla de la línea base se lee con ese cuidado y la hipótesis de diciembre («lo que se
paga es releer contexto») queda en pie pero con otra causa inmediata: no es EZ devolviendo mucho, es la sesión
que se retoma.

Lo que sí es de EZ y vuelve a aparecer: `recall --full` se pidió dos veces, 55 y 54 KB, el operador leyó el
archivo entero las dos veces y nada de eso entró en su respuesta. Es el mismo arrastre anotado el 19 de
diciembre por otra puerta, y ahora se paga doble, porque lo que se lee agranda el contexto que después se
reescribe.


## 2026-12-25 — El PATH que el instalador no debe romper

`install.ps1 -AddToPath` leía el PATH del usuario con `[Environment]::GetEnvironmentVariable`, que lo devuelve
**ya expandido**, y lo escribía de vuelta entero. En una máquina cuyo PATH usa variables, eso convierte
`%USERPROFILE%\...` en una ruta fija y rompe el PATH de la persona, que es un daño peor que no poder escribir
«ez» a secas.

Ahora se lee del registro con `DoNotExpandEnvironmentNames` y se escribe conservando su tipo, y todo el paso va
en un `try` que nunca deja la instalación por la mitad: si no se puede escribir el PATH, EZ ya quedó instalado y
el script dice con qué ruta llamarlo. Sin `-AddToPath` no se toca ninguna variable, como antes.

Queda sin correr en Windows: el instalador de PowerShell nunca se ejecutó de punta a punta, y esto hay que
probarlo en una carpeta nueva, no sobre la instalación de Naza.


## 2026-12-25 — La página que se cita tiene que ser la página donde está el texto

Leídas a mano sobre los artículos reales, 13 citas servidas por EZ: las 13 son texto real de su artículo, y
**4 están una página corrida**, las cuatro del mismo artículo. La página que lleva una afirmación es la que dio NotebookLM, el cotejo ya sabía
dónde está el texto, y esa diferencia no llegaba nunca a lo que `ez recall` sirve, porque el cotejo es un
informe de su propia corrida. Una tesista citaría la página equivocada.

Ahora cada pasaje de lo que se sirve, que son un puñado, se busca en su propio PDF: la respuesta trae
`page_found` y `page_level` al lado de `page`, más `continues_on` cuando el pasaje empieza en la página citada y
sigue en la siguiente. Nada se reescribe, porque lo que dijo la fuente es parte del registro, y el `next_action`
avisa cuántos pasajes no coinciden y manda citar `page_found`. El barrido del árbol de corridas sigue siendo uno
solo: las fuentes que ya buscaba `recall` son las que se usan acá.


## 2026-12-25 — Una palabra que el cotejo ni siquiera puede comparar no vale como ausente del corpus

El veredicto de `corpus_fit` baja a `thin` o a `absent` cuando la pregunta trae una palabra que el corpus no
tiene. `kin`, que es quien lo decide, **no compara palabras de menos de seis caracteres**: ni el prefijo ni la
cola se miran, así que para ellas solo sabe responder por pertenencia exacta. En una base chica, que es la del
tesista que recién arranca, eso es ruido puro: «arma», «estos», «debe» y «crio» mandaron a `absent` o a `thin`
preguntas que el corpus sí respondía.

Desde ahora una palabra más corta que ese límite no cuenta como ausente del corpus. Puntuado sobre los **dos**
bancos y las **dos** bases, como manda la lección de ayer: v3 con la base llena 24 de 32 (igual), v3 sin lo
extraído 27 → **28**, v4 con la base llena 12 de 14 (igual), v4 sin lo extraído 10 → **13**. No rompe ninguna
pregunta y las graves siguen siendo R23, R24 y R28. Lo que se pierde está dicho y no se tapa: si el tema de una
pregunta es una palabra corta, como «sars», deja de pesar; en R33 la sostiene «escapan», y ningún banco tiene
todavía un caso que lo ponga a prueba solo.

Dos cosas que la medición dejó en claro y conviene no volver a mezclar. La primera: la guarda del idioma sigue
contando todas las palabras que el corpus no tiene, cortas incluidas, porque mide si la pregunta está escrita en
otra lengua que los PDF y ahí las cortas son la señal más clara; sacarlas de las dos cuentas hacía que «¿Qué
dice el artículo con DOI …?» saliera `absent` sobre un corpus en inglés sin afirmaciones entregadas. La segunda:
**N01 sigue mal** y la regla no lo arregla. Sale `absent` con la base chica por «enlaces», de siete letras, con
0,33 de cobertura contra el piso de 0,35, y no hay umbral que lo salve, porque N02, que es ausente de verdad,
tiene exactamente la misma cobertura. Es el mismo límite que R23, R24 y R28: el veredicto léxico no distingue
una pregunta vecina de una respondida, y lo que queda es el procedimiento, o sea lo que `must_do` le obliga a
hacer al operador antes de hablar.


## 2026-12-25 — El instalador de Windows no instalaba nada, y recién se vio corriéndolo

Primera corrida de `scripts/install.ps1` en una Windows de verdad, en carpeta nueva y sin tocar ninguna
instalación: **se cortaba en el primer chequeo y no llegaba a instalar nada**. Windows PowerShell 5.1, que es el
que trae Windows y el que usa el comando de `SETUP.md`, le saca las comillas dobles al código que le pasa a
Python, así que `print("%d.%d" % sys.version_info[:2])` llegaba sin comillas y Python cortaba con
`SyntaxError`; la persona veía ese error y después «You cannot call a method on a null-valued expression», que no
dice qué hacer. El chequeo ahora se escribe sin comillas dobles adentro.

Con eso corregido el resto termina en 81 segundos y 54 MB (entorno 29 s, pip 17, EZ y dependencias 32 con la
caché vacía), el PATH queda bien, una segunda corrida no duplica la entrada y el `ez` instalado arranca. Tres
cosas más que salieron de esa corrida y que estaban rotas de otra manera: el archivo no tenía BOM, así que
PowerShell 5.1 lo leía con otra codificación y los acentos salían rotos («ayÃºdame»); un usuario sin PATH propio
hacía fallar la lectura del tipo del valor y, peor, igual terminaba mandándolo a escribir `ez` a secas, que no
podía andar; y escribir el PATH en el registro no le avisa a Windows, así que una terminal nueva podía seguir sin
encontrar `ez` hasta cerrar sesión, cosa que ahora se avisa con `WM_SETTINGCHANGE` (`SetEnvironmentVariable`, que
avisa solo, sigue descartado porque expande los `%…%`).

Falta todavía, y se dice para no darlo por probado: la escritura en el PATH real con una terminal nueva, que
pide el permiso de la persona porque le deja una carpeta en su configuración; `ez setup --install-notebooklm`; y
un Windows limpio, porque la máquina donde se corrió ya tenía Git y Python. Aparte, el comando de `SETUP.md` baja
el script de `main`, donde todavía no está: hasta que esta rama se fusione, ese comando no puede funcionar.


## 2026-12-25 — Lo que el operador no puede decir tiene que estar dicho con los números adentro

La corrida del arnés con el código del clon dejó tres afirmaciones que el operador no había comprobado: una
ausencia sobre una obra de 83 páginas habiendo leído 3, un «releí cada página pedida» que era falso, y un conteo
de artículos armado a partir de lo que `ez recall` le sirvió, que son los mejores y no todos. Las tres eran
indecibles con lo que tenía, y los datos que lo muestran ya estaban en la respuesta: `coverage` traía las
páginas leídas y el total, y la base sabe cuántas obras tiene. Lo que faltaba era que la obligación los dijera.

Ahora el `must_do` de `ez pdf` dice cuántas páginas de esa obra se leyeron y de cuántas, con sus números, que
no se diga ni se dé a entender que se leyó más, y que con páginas sin leer una ausencia es indecible; sin
ninguna página entera, prohíbe hablar de la obra. `ez recall` devuelve `sources_in_project` y su `must_do` da
ese número como el único que se le dice a la persona. Ninguna de las dos cosas es un cálculo nuevo: es poner el
número donde está la orden, que es la diferencia entre una regla que se cumple y una que hay que deducir.


## 2026-12-25 — La página equivocada la ponía EZ, no NotebookLM

Las 52 citas de la tesis de Melo que caían en otra página, abiertas por fin, no eran ni un desfase de
numeración impresa ni un error de la fuente: **la página la calcula EZ** y la calculaba mal. En las respuestas
NotebookLM da el pasaje y su posición, nunca una página; `find_page` tomaba tres tramos de seis palabras (del
comienzo, del medio y del final) y devolvía **la primera página que tuviera cualquiera de los tres**. En una
tesis el epígrafe de una figura está también en la lista de figuras y el título de una sección en el sumario, y
esas páginas van primero, así que la cita terminaba apuntando a las preliminares. No era de esa tesis sola:
sobre las 6.365 citas de las 30 fuentes, **264 de 22 obras** apuntaban a otra página (Melo 59, Birch 53,
Albaum 19, Mizuno 17, y 116 repartidas en otras 18). En los artículos cortos no hay lista de figuras y alcanza
con que una frase del pasaje se repita antes.

Ahora la página se elige por cuántos tramos del pasaje comparte, no por ser la primera que comparte uno: en la
figura de la tesis, la lista comparte 13 tramos y la página de verdad 165. Medido sobre esas mismas 6.365 citas,
las 264 vuelven a su página, 11 que solo coincidían por palabras pasan a comprobadas, 16 que no tenían página la
tienen, y **ninguna de las 3.983 que ya estaban bien se movió**.

El pasaje que cruza el corte de página se resolvió diciendo las dos cosas, y no eligiendo. La primera versión
citaba por donde EMPIEZA el pasaje, para no mover 8 citas que ya estaban bien; medida, esa salvedad decidía 414
citas y en 184 mandaba a una página con menos del 10 % del pasaje, que es exactamente el caso que una lectura a
mano ya había encontrado (cuatro fragmentos citados en la página 5 de Batt 2020 cuyo texto está entero en la 6).
Así que `page_span` devuelve la página del grueso del texto y, aparte, `starts_on` cuando el pasaje empieza en
otra; la cita lleva las dos y ninguna regla tiene que elegir mal. `starts_on` solo se informa si la página
ganadora no tiene el comienzo, para que una frase repetida antes (una entrada de tabla, una remisión) no pase por
el principio del pasaje.

Dos cosas que esto no arregla y conviene decir. Las respuestas ya guardadas conservan el número viejo, así que
la corrección vale para lo que se extraiga de ahora en más; para lo ya guardado, lo que sirve es lo del cambio
anterior, que `ez recall` busque el pasaje en su PDF y sirva `page_found` junto a la página citada. Y la
numeración impresa de esa tesis difiere del archivo en uno en las 100 páginas del cuerpo: quien busque la hoja
por el número impreso va a caer una página después, lo que no es el error de acá pero es la misma molestia para
la persona.


## 2026-12-25 — Dónde empieza el pasaje era el mismo error del sumario, al revés

Medida la regla nueva sobre las 6.365 citas: **ninguna queda en otra página**, Batt 2020 ya cita la 6 y dice que
empieza en la 5, y las tres que empezaban dos páginas antes (Birch 2008, Hart 2024, Zhang 2020) quedan bien. Pero
`starts_on` salió con un error propio y de la misma familia: tomaba la **primera** página del documento con esas
seis palabras, así que de las 434 citas que lo llevan, 35 apuntaban cinco o más páginas antes (la 9 en vez de la
138, que es otra vez el sumario) y 4 apuntaban **después** de la página citada. Ahora es la página más cercana
**antes** de la citada, y si no hay ninguna antes no se informa nada, porque un comienzo que aparece después no
es dónde empieza el pasaje. Eso deja las 35 en su página inmediata anterior, saca `starts_on` de las 4 y no
mueve las otras 395.

Lo segundo que salió de esa medición es del cotejo y no de la página: las 8 citas de Birch 2011 y Trötschel 2013
que ahora citan la página de llegada dejaban de contar como comprobadas, porque `spans_pages` solo miraba hacia
adelante y su texto está repartido entre la página anterior y la citada. Ahora `locate` también prueba la página
de antes pegada a la citada, con la condición de que el pasaje CRUCE de verdad, es decir que empiece antes del
final de esa página y termine después: un pasaje entero en la página anterior sigue siendo `another_page`, porque
decir que cruza sería inventar un corte.

Quedan dos casos sueltos que no se tocaron, para no inventarles regla sin medirla. Uno: en Zhang 2020 las páginas
2 y 34 empatan con 53 tramos y gana la 2 por ser la más temprana, cuando el comienzo está en la 33, así que el
desempate debería mirar dónde empieza el pasaje. Otro: en Jankute 2015 una cita de 16 tramos de 48 sigue cayendo
en el sumario. Son 3 citas de 6.365 y la regla para arreglarlas hay que puntuarla antes de escribirla.

Medido ya con esa regla, sobre las mismas 6.365 citas: `starts_on` lo llevan 430 (414 en la página anterior y 16
dos páginas antes), **ninguno** a más de dos páginas ni después de la citada, **ninguna cita queda en otra
página**, y las 8 de Birch 2011 y Trötschel 2013 vuelven a contar como comprobadas. El pasaje queda ubicado en
la página que cita en **4.258 de 6.365 (66,9 %)** contra 3.983 (62,6 %) con las páginas guardadas, sin perder
ninguna de las que ya estaban bien: las 275 que se suman son las 264 que caían en otra página y 11 que antes solo
coincidían por palabras. De las 2.107 restantes, 1.950 solo coinciden por palabras y 157 no llegan ni a eso.
Cuidado al leer estos números junto a los de más arriba: el 66,9 % mide si el pasaje está en la página citada,
mientras que el 47,9 % de hoy a la mañana era más exigente, porque además descartaba las afirmaciones de ausencia
y las que traen números sin respaldo.

## 2026-12-27 — Auditoría con PDFs propios: EZ empata con el agente solo

47 artículos de nanofluidos, 8 preguntas, clave commiteada antes de correr, corrección a ciegas. De 90 datos, EZ con Sonnet entregó 87; Sonnet solo,
88; Sonnet con una página de método, 90 a cinco veces el costo; NotebookLM, 58. En las preguntas que recorren toda la bibliografía el agente no
usa lo que trae `ez find`: escribe scripts. Leída entera, esa búsqueda mostraba un pasaje de 31 de los 90. La segunda lectura (`ez check`) es lo que
parece mejorar algo, y se puede saltear. Causas, qué sacar y recomendación en
`docs/evaluation/auditoria-pdfs-propios-2026-12-26/diagnostico.md`. No cambió código: falta la decisión.

## 2026-12-27 — Los PDFs propios: EZ rinde cuentas de cada artículo

Lo que pedía el diagnóstico de la auditoría, construido en `answers.py`:

- `ez find` da una fila por artículo que coincide, con sus tres mejores fragmentos, en tandas que avisan cuántos faltan. Con las búsquedas que
  había hecho el agente, muestra 89 de los 90 artículos con el dato (antes 31 con pasaje) y la página correcta en 81 (antes 21), en 1,4 s. El
  piso de coincidencia (`MATCH`) se eligió con estos mismos datos: falta verlo con otra bibliografía.
- Los artículos sin ficha se nombran por cómo empiezan, y `texts` deja el texto por página para que el agente busque a su manera.
- `ez answer` lleva la cuenta: cada artículo que coincide queda citado o descartado con motivo (`--set-aside`). No acepta un «no está» con
  artículos sin decidir, y ese «no está» puede traer lo más cercano con su frase. Dice todos los errores juntos y admite `--file`.
- La segunda lectura es parte de entregar: `next_action` no dice «Entrega» sin ella, la página dice quién leyó y lo que no cambia la conserva.
- Se sacaron `about_it`, `abstract_ends` y `not_cited`, el mapa del JSON de `ez add` (sigue en la página) y las reglas de NotebookLM en estos
  comandos. La guía es una página: `docs/agent/pdfs-propios.md`.

Probado con un agente Sonnet en dos preguntas de la auditoría: leyó solo esa guía, decidió sobre los 47 artículos, citó los 15 obligatorios de la
pregunta de Maxwell (antes omitió uno) y registró el «no está» como tal. Tardó 309 s, más que antes, y mostró tres defectos ya corregidos
(rechazaba «TiO2» por el 2, repetía 25 KB antes de poder entregar, y el agente escribía mal los marcadores). Es una corrida sobre preguntas ya
conocidas: dice que el camino funciona, no que EZ gane. Esos arreglos y volver otro día se probaron después (entrada siguiente).

## 2026-12-27 — Volver otro día, y lo que un artículo imprime después de sus referencias

- **Lo guardado se entrega.** Un agente nuevo, con la misma pregunta en otras palabras, reconoció la respuesta guardada y aun así rehízo todo: 198 s,
  ningún artículo nuevo y uno menos. Ya tenía los artículos a la vista. Ahora `ez find` muestra primero las preguntas ya respondidas, y los artículos
  recién con `--new`. Con eso la entregó en 72 s y 0,18 USD (una prueba; en la auditoría, 245 s y 0,59 USD). `ez add` avisa si esos PDFs ya están en
  otro proyecto, porque ese agente los había cargado de nuevo con otro nombre (`--separate` para insistir).
- **Tablas, figuras y apéndices tras las referencias** (`APPENDIX_HEADING`): en 95 documentos se recuperan 109 páginas de contenido, ninguna con aspecto
  de lista de referencias. El diagnóstico lo daba por menor porque en su clave no costaba ningún dato. También cambia los pasajes de `ez recall`.
- **DOI impreso solo al final**, junto a «Cite this article as»: se toma ese (`OWN_DOI`). Quedan 6 de 47 artículos sin ficha.
- **Probado y sacado:** exigir un motivo propio para descartar los artículos que más coinciden. En la pregunta del tamaño siguió en 9 de 10
  obligatorios y pasó de 140 a 264 s. El que falta es una revisión que dice que no hay consenso; el agente la mira y la descarta.
- Marcadores de las tres respuestas nuevas y de la repetida: ninguno mal escrito.

## 2026-12-28 — Qué se puede afirmar y qué estudio lo respalda (`ez support`)

EZ entregaba como respaldada cada oración a la que NotebookLM le ponía una cita, y NotebookLM cita una fuente porque habla del tema. Para
una tesis hace falta saber quién lo halló, quién lo toma de otro y quién halló lo contrario.

**Primer intento, descartado:** juzgar las oraciones centrales de NotebookLM contra los artículos que cita. En una corrida real (25 artículos,
73 oraciones) las centrales eran en parte títulos de lista, 53 tenían un solo artículo detrás y entre los pasajes había una licencia de
revista y fragmentos de un símbolo. No hay nada que juzgar ahí, y el artículo que contradice nunca está entre las citas.

**Lo que quedó** (`packages/ez/support.py`): el agente escribe de 4 a 8 afirmaciones a partir de ese panorama, con sus búsquedas; EZ las busca en
todos los artículos del proyecto y arma hojas por artículo (comienzo, conclusión, pasajes); lectores económicos, sin la pregunta, deciden artículo
por artículo; EZ comprueba cada frase en su página y que un hallazgo no salga de una oración que cita a otro. El registro es del proyecto: otro
día la misma afirmación conserva sus estudios y solo se leen los artículos nuevos. Aparece en el informe, `ez draft`, `ez recall`,
`ez status --answer` y MCP (`ez_support`). La entrega ofrece esto en lugar de `--verify`, que sigue estando.

**Caso real:** 7 afirmaciones, 25 artículos, 147 pares, 7 lectores a la vez, 2 min 30 s. En la afirmación sobre un mecanismo discutido, que NotebookLM
resumía como «debate abierto», quedaron 2 artículos que lo hallaron, 3 que hallaron lo contrario y 8 que solo lo repiten de otros. De las 147 frases
que copiaron los lectores, una no estaba tal cual en su página y EZ la devolvió. La misma pregunta con otras palabras (`ez recall`) trae la misma
afirmación con los mismos estudios.

**El encargo del lector:** con el primero deducían («X no cambia, luego Y no aporta» como «contradice»), daban por hallazgo un «podría deberse a» y ponían
«dudoso» donde el artículo no lo había estudiado. Con el que quedó, 20 de 39 juicios cambiaron, casi todos hacia lo más prudente.

**También:** una carga que se corta porque el programa escribe de más (`output_limit`) se retoma sola. Frenó la corrida dos veces en 25 artículos, con el
artículo ya en NotebookLM. El journal guarda ahora lo último que dijo un programa que falló; la causa del exceso no se conoce.

**Los artículos que entran después** (mismo día): cada uno se compara solo con lo que ya estaba afirmado, venga de otra investigación o de `ez add`. La
afirmación guarda cuánto valía (`settled`) y cada cambio con su fecha (`changes`); `ez support` lo dice antes que nada, los informes de los otros días se
reescriben salvo que la persona los haya editado, y `ez add`, `ez recall` y `ez research --plan-only` avisan cuando falta comparar o cuando la pregunta ya
tiene algo afirmado. Los estudios que una afirmación ya tenía no se van porque entren otros: el peso de las palabras cambia con cada artículo, y antes
eso podía sacarlos. **Caso real:** 5 artículos nuevos contra 7 afirmaciones, 27 pares en 2 lectores y unos 2 minutos. Una que estaba «con respaldo propio»
pasó a discutida: un artículo de 2018 halló que no hay efecto medible; se confirmó en su página. Otras tres siguieron discutidas con estudios nuevos.

**El párrafo citado** (`packages/ez/paragraph.py`, mismo día): `ez draft` da las afirmaciones y sus estudios; el agente escribe prosa y marcadores, sin un
autor ni un año, y `--check` pone las citas y las referencias (APA 7, más `.bib`) y guarda, debajo del texto, la frase y la página de cada oración. El
marcador pasó de nombrar una página a nombrar un juicio (`[EZ:<par>]`: este artículo para esta afirmación), y por eso EZ puede rechazar un estudio que
solo menciona el tema, un hallazgo contado sin los que hallaron lo contrario, posturas opuestas en la misma cita, una cifra que no está en la frase de sus
estudios, una cita escrita a mano o una afirmación con artículos sin leer. Lo que es de segunda mano sale «citado en». Si después cambia una afirmación, el
aviso dice en qué párrafo está escrita.

**Artículos sin ficha:** las copias de autor no imprimen su DOI. EZ busca el título en Crossref y acepta la ficha si el título entero y todos los autores están en
la primera página; con otro título y los mismos autores la propone (`maybe`) y la persona decide (`ez add --doi`). De 6 sin ficha, 5 la consiguieron solos y 1 quedó
propuesto. Crossref admite una búsqueda por vez: con cuatro a la vez rechazaba algunas y cada intento dejaba sin ficha a otro artículo. Repetir una carpeta ya no
vuelve a consultar lo que tiene ficha (22 artículos: de más de un minuto a uno o dos segundos).

**Caso real:** un agente que solo leyó la sección «Redactar» escribió el texto en 75 s, con 16 referencias y sin rechazos. Al comparar con `trace` corrigió solo una
atribución que `--check` no puede ver. De 22 usos de un estudio, dos no se sostenían: los lectores habían copiado la frase hasta justo antes de «[24,26]» y de
«Hamilton and Crosser [30]», y pasaron por hallazgos propios. EZ mira ahora cómo sigue la frase en la página, al registrar la lectura y al armar el párrafo.
En el registro entero eran 6 de 41 hallazgos.

**Falta:** lo que quedó anotado al final de la entrada siguiente.

## 2026-12-28 — Cuánto aciertan los lectores, y dos lecturas más antes de citar

Se midió contra una clave: un modelo más fuerte leyó los 30 artículos enteros, sin ver lo que había dicho el lector económico, y juzgó los
mismos 174 pares de artículo y afirmación. La clave es de otro modelo y no de una persona, y en varios pares admite dos respuestas: «con
segunda» cuenta las dos.

| | Hallazgos y contradicciones bien, de los que dio (con segunda) | Encontrados, de los de la clave | «Dudoso» |
|---|---|---|---|
| Encargo anterior, 174 pares | 27 de 39 (31) | 27 de 41 | 42 |
| Encargo nuevo, solo, 142 pares | 25 de 39 (31) | 25 de 30 | 5 |
| Encargo nuevo y otro económico que confirma, 142 pares | 24 de 35 (29) | 24 de 30 | 5 |
| Encargo anterior y un modelo intermedio que confirma, 174 pares | 27 de 32 (30) | 27 de 41 | 42 |

En las filas del encargo nuevo faltan 32 pares cuya frase no pasó el control. Lo que cambió:

- **El encargo pregunta en orden**: si el artículo tiene algo propio, si se dan las condiciones de la afirmación, y qué le salió. Antes, uno de
  cada cuatro juicios era «dudoso» y casi todos eran citas o menciones.
- **Un hallazgo no se cita hasta que otro lector lo confirma** (`confirmar-…txt`, una segunda vuelta de `sheets`). Si no coinciden, queda lo
  que afirma menos. De 8 errores graves, un lector económico dejó 6 y uno intermedio 2, sin descartar ninguno cierto. Por eso el económico
  lee todo y el intermedio solo confirma: son unas 40 de 174, en dos hojas.
- **Cómo se le pregunta importa**: la primera versión decía «halló lo contrario de esto» y el lector se perdía en la doble negación; descartó cinco
  estudios en contra que eran ciertos. Ahora dice A FAVOR o EN CONTRA y qué le salió al artículo.
- **EZ recupera la frase de la página** (`as_printed`) cuando el lector la copió con un guion menos, sin la referencia o con la página vecina:
  se guarda el texto de la página, nunca la copia. Una negación o una cifra distinta no se corrige: se rechaza.
- **Otro lector compara el párrafo con sus estudios** antes de entregarlo (`ez draft --check`, `--reader`). Con 25 oraciones, 12 de ellas con un
  error puesto a propósito (más general, más seguro, al revés, otra condición), un lector económico halló 11 en cada una de dos pasadas y no
  objetó ninguna de las 13 buenas.

**Se probó y no quedó:** darle toda la lectura a un modelo intermedio (en 106 pares no juzgó mejor y costó varias veces más), y pedirle al que
confirma que nombre la condición, que no mejoró nada.

**Falta:** repetir la medición en otro tema, porque el encargo nuevo se escribió mirando estos errores, y una clave leída por una persona.

## 2026-12-28 — La copia del autor se reconoce sola, y se dice cuando es la de arXiv

En un tema nuevo, de otra disciplina, EZ bajó 20 PDFs y pidió confirmar a mano los 20: eran copias de arXiv o de los autores, que no traen el
DOI de la revista, y sin DOI ninguna pasaba.

- **Vale también el título entero con todos los autores** en la primera página (`signed`, la misma regla que ya usaba `ez add`), si no aparece el
  DOI de otro trabajo. El DOI de la propia copia en arXiv y el de plantilla sin llenar («nnnnnnn.nnnnnnn») no cuentan como de otro. De los 20
  quedó 1 por confirmar, con el título impreso de otra manera.
- **«Correction» ya no frena un artículo** cuando es una palabra del resumen («error correction»), solo cuando encabeza un aviso.
- **El párrafo citado dice qué se leyó en la copia de arXiv** (`arxiv_copies`, por el sello de la primera página): la referencia es la de la
  revista, y la página o una cifra pueden ser otras. Eran 17 de los 26 artículos. Que falte el DOI no sirve de señal: en el tema anterior habría
  dado una falsa alarma en más de diez artículos publicados.
- **Una frase que termina no toma lo que sigue**: el control de hallazgos ajenos (`borrowed`) rechazaba la última oración de un resumen porque
  la Introducción empieza con una cita.

## 2026-12-28 — Si NotebookLM falla, la pregunta se responde igual

Un agente ajeno, que solo tenía la guía, recibió el pedido de un párrafo citado sobre una pregunta ya trabajada: 26 artículos bajados y sus
siete afirmaciones leídas y confirmadas. Vio la corrida detenida porque NotebookLM no había cargado los artículos y contestó que todavía
no había respuesta. EZ la tenía y no lo decía en ningún lado.

- **La pausa ofrece la salida.** Con los artículos ya reunidos, cualquier pausa de NotebookLM dice que `ez support <corrida>` los lee sin él,
  y trae las dos opciones en `choices`. Un fallo de integridad no la ofrece.
- **`ez support <corrida>` y `ez draft <corrida>` ya no exigen la respuesta de NotebookLM**, solo que la corrida haya terminado de reunir sus
  artículos.
- **`ez status` y `ez projects` dicen que ya hay afirmaciones** (`answered_statements`) y con qué comando se usan.
- **No hallar un efecto no es hallar lo contrario** (`no_effect`). EZ contaba «3 hallaron lo contrario» y solo uno lo había hallado: los otros dos no
  encontraron diferencia. Lo decide el modelo intermedio que ya confirma los que están en contra («sí, al revés» o «sí, sin efecto»), sin una
  lectura más; un «sí» a secas se vuelve a preguntar. Lo confirmado antes de este cambio queda como estaba.

**Se midió en un tema nuevo, que el encargo de lectura nunca vio** (otra disciplina, 13 artículos de 26 elegidos al azar, 86 pares, con una
clave hecha a ciegas por un modelo más fuerte que leyó los artículos enteros):

| | Hallazgos y contradicciones bien, de los que dio (con segunda) | Encontrados, de los de la clave | Errores graves |
|---|---|---|---|
| Lector económico solo | 11 de 21 (17) | 11 de 11 | 4 |
| Y un modelo intermedio que confirma | 11 de 17 (17) | 11 de 11 | 0 |

Es la medición que faltaba en la entrada anterior, y es chica: 17 juicios, con la clave de un modelo y no de una persona. De los 13 estudios
en contra, el que confirma separó bien los 13 entre «al revés» (9) y «sin efecto» (4), según la frase de cada uno. Lo que más se le escapa al
lector económico son las citas de segunda mano: 13 de las que marcó la clave las dio por simples menciones. No hace citar nada falso, pero
esconde de dónde sacar el estudio original.

## 2026-12-28 — El párrafo citado, escrito por un agente que solo tenía la guía

Se le pidió a un agente ajeno (modelo intermedio, sin nada de este repositorio salvo `AGENTS.md`) el párrafo de esa misma pregunta. Cuatro
intentos; cada falla cambió algo en EZ:

- **Contestó con los resúmenes de los candidatos.** Abrió `screening-request.json`, escribió que los estudios coincidían, calló a los tres que
  no y citó uno que no se había bajado. Ese archivo empieza ahora por `not_evidence`, y el índice de la carpeta del proyecto le dice al agente
  que ahí no están las respuestas y con qué comando se piden. El índice se reescribe también cuando se registran lecturas sin NotebookLM.
- **Llamó «longitudinal» a un experimento controlado, y el segundo lector no lo vio.** Tres lecturas, con dos modelos, lo dejaron pasar. Había
  dos causas. La hoja mostraba del artículo su primera página recortada, que se iba en afiliaciones y se comía el método: ahora muestra el
  título y el abstract, igual que las hojas de `ez support`. Y pedía un veredicto por oración aunque citara cuatro estudios: ahora pide uno
  por cada estudio, con tres preguntas (si halló eso, si es esa clase de estudio, si la cifra mide lo que dice), y la objeción dice de cuál es.
- **Quien escribe recibe también el abstract** de cada estudio (`articles`), y el pedido de decir con quiénes trabajó cada lado cuando los
  resultados se oponen.
- **`[EZ:a, EZ:b]` se entiende como `[EZ:a, b]`.** Rechazarlo costaba una vuelta y no protegía de nada.
- **Del párrafo entregado se guarda el nombre y no la ruta entera.** Con la ruta, corregirlo en una copia de la carpeta escribía sobre el de la
  carpeta original, y mover la carpeta hacía perder el aviso de que un estudio nuevo lo contradice.

Con la hoja nueva, sobre el mismo borrador de 20 citas, las tres lecturas vieron lo de «longitudinal»; el veredicto por estudio solo, sin el
abstract, no había alcanzado. El modelo intermedio encontró además una cifra que medía otra cosa, que el económico vio en una de dos: por eso
la guía pide ahora uno intermedio para esta lectura. Es un solo borrador, y no hay una clave de cuántos errores tenía en total.

Se repitió con la hoja nueva la prueba de 25 oraciones sueltas de otra pregunta, 12 de ellas con un error puesto a propósito: el intermedio
acertó las 25; el económico vio 11 de las 12 en dos lecturas, pero en una objetó una oración sin cita que solo resumía y dejó cuatro sin
escribir, aunque dijo haber leído todas. EZ no le cree la cuenta: las que faltan se vuelven a pedir.

El tercer y el cuarto intento siguieron el camino entero solos: 170 s y 0,40 USD, 275 s y 0,71 USD, con los que hallaron lo contrario y los que
no hallaron efecto contados. Son anteriores a la hoja nueva.

## 2026-12-28 — Una pregunta de cero, para alguien que no usa NotebookLM

Primera investigación hecha entera por un agente ajeno, en una carpeta vacía, con una pregunta nueva y una persona que dijo: «No tengo cuenta de
NotebookLM ni quiero abrir una».

- **EZ no la escuchaba.** Le planeó cuatro consultas a NotebookLM y le anunció entre 15 y 25 dólares, medidos con otro camino. Ahora se elige en
  el plan: `ez plan … --delivery articles`. La corrida busca, criba y descarga igual, no llama a NotebookLM en ningún momento y termina en
  `NEEDS_READING`, con los artículos listos para `ez support`. En la segunda prueba el agente lo eligió solo.
- **`ez wait` contesta siempre en JSON.** La guía dicta al subagente que espera «repite mientras diga `running: true`», con el comando sin
  `--json`; en texto plano esa palabra no estaba, y el subagente siguió preguntando por una corrida que ya se había detenido.
- **Lo que no es de nadie.** En el párrafo de la otra pregunta, el control por estudio encontró en el primer borrador errores de verdad (tres
  estudios metidos en una cifra de telemetría ajena, una encuesta contada entre los experimentos). Pero dejó pasar una coletilla que ningún
  estudio decía, «lo que podría explicar por qué los beneficios son más pronunciados en tareas acotadas», porque se preguntaba por cada estudio y
  no por la oración. Ahora se pregunta también por la oración entera: las dos lecturas que se repitieron la objetaron, y en la prueba de las 25
  oraciones el modelo intermedio sigue acertando las 25.
- **Las referencias, completas.** El agente las recibía enteras y al copiarlas abreviaba autores y revistas. La instrucción lo dice ahora.
- **La segunda ronda ya no llega tarde.** El agente incluyó 38 de los 40 lugares en la primera, y para los trabajos que todos citan, que vienen en
  la segunda, quedaron dos. Cuando no alcanza el lugar, EZ dice cuántos quedan, trae los que ya entraron (`included`) y deja cambiar uno por otro
  con `--exclude` y `--include` juntos.
- **`--key` repetido marca todos.** Se quedaba con el último sin avisar.
- **Tres PDFs más se reconocen solos**, de los cuatro que pedían confirmación entre 26: el registro no tenía DOI y la página sí, el DOI venía
  cortado al final de un renglón, y Zenodo da un número a la obra y otro a cada versión. En los tres la página imprime el título entero y a todos
  los autores. El cuarto imprime el DOI de otro trabajo y se sigue preguntando.
- **El material para redactar pesa menos**: el abstract va solo en los estudios que lo hallaron ellos mismos (de 43 a 35 KB en la pregunta de los
  asistentes de IA).

**La corrida entera:** 25 minutos y 5,07 USD equivalentes en total, con un agente de modelo intermedio y lectores económicos: 40 artículos elegidos,
23 bajados y leídos, 7 afirmaciones. La respuesta trajo los estudios a favor y los que no hallaron efecto, cada uno con su página y su frase, y dijo
qué artículo clave no se pudo bajar. Unos cinco minutos se fueron en la espera que no terminaba. El plan muestra ahora ese costo y dice que es una sola corrida.

- **«En parte» y «no» juntos es una discusión, no una refutación.** Cuatro estudios habían hallado en parte que las características de la persona
  cuentan, y uno no había hallado ese efecto; EZ lo daba por `contradicted` y la respuesta dijo que no tenía respaldo. Ahora es `disputed`, y ni la
  respuesta ni el párrafo pueden callar a los que lo hallaron en parte. Lo ya guardado se corrige solo la próxima vez que se consulta, y se avisa
  como cambio.
- **No se midió cuánto acierta en este tema**: no hay clave. Se leyó la respuesta contra lo que EZ registró, no contra los artículos.

**El párrafo para la tesis, pedido después:** 9 minutos y 1,88 USD más, así que de la pregunta al párrafo con sus referencias fueron 34 minutos y
6,95 USD. El segundo lector objetó dos oraciones: una atribuía a un estudio algo que ese estudio citaba de otro, y otra le atribuía a un factor lo que
el artículo decía de otro. El agente corrigió las dos. Salieron tres cosas para EZ:

- **Una referencia sin revista ni DOI pasaba sin aviso.** La búsqueda en OpenAlex y en Crossref traía revista, volumen y páginas, y EZ los descartaba;
  de los 40 artículos elegidos, 7 no tienen DOI y no había de dónde completarlos. Ahora se guardan. Un repositorio no cuenta como revista. Si aun así
  falta, la referencia dice `[COMPLETAR dónde se publicó]`, da el enlace y sale en `incomplete_references`.
- **El volumen y las páginas salen de un solo registro**, el de la editorial cuando está: juntar páginas de un índice con el número de artículo de la
  editorial da una referencia que no es ninguna de las dos.
- **«Bloom et al. (2015) hallaron… (Bloom et al., 2015)»**: si el estudio ya se nombra en la oración, EZ no repite el paréntesis. Lo de segunda mano
  lo conserva, porque ahí va el «citado en».

**La misma pregunta otro día, en otra sesión y con otras palabras:** 53 segundos y 0,13 USD. Respondió con los mismos estudios, sin buscar de nuevo ni
releer. Mostró dos fallas:

- **Un trabajo tenía un año en la respuesta y otro en la referencia.** El índice da el año en que se publicó en línea y la editorial el del volumen:
  pasaba en 3 de los 11 trabajos con ficha. Ahora la ficha de la editorial se pide una vez, al bajar el artículo y al correr `ez support`, y con ella
  citan la respuesta, `ez recall` y el párrafo. Lo que Crossref no tiene se recuerda; lo que no contestó se vuelve a pedir. Queda afuera el informe de
  NotebookLM de una corrida vieja, que se escribió con el año del índice.
- **El agente contó que una afirmación había cambiado «al incorporarse nuevos estudios», y no había entrado ninguno**: era la corrección de más arriba.
  `changes` venía sin artículos y sin motivo, y la guía decía que eran artículos nuevos; el informe también decía «Se sumó». Ahora cada cambio dice si
  el artículo entró, si se volvió a leer (`before`, lo que se le había anotado) o si no hubo ninguno (`why`). Releer algo con el mismo resultado ya no
  cuenta como cambio.

## 2026-12-28 — Un estudio que nombra la persona: `ez add --paper`

«Mi tutora me nombró un estudio de Gibbs, Mengel y Siemroth que encontró que en casa rinden menos. ¿Lo podés sumar y decirme si cambia lo que ya me
habías dicho?» Es el caso de volver otro día, y no había camino: el agente propuso otra investigación, con cuatro preguntas a NotebookLM y entre 5 y
12 USD, por un artículo.

- **`ez add --paper "<autores y título, o DOI>" --project <p>`.** Sin DOI devuelve candidatos y no carga nada: una ficha por trabajo aunque esté
  registrado cinco veces, la de la revista si la hay, y solo los que firman las personas nombradas. Con el DOI busca la copia abierta, la comprueba
  como las de una investigación y la suma; después `ez support --project` la compara con todo lo afirmado. Si no puede confirmar que sea ese, guarda el
  PDF en `por-confirmar` y muestra cómo empieza. Si no hay copia, da el enlace; si la hay y no se dejó bajar, da el enlace de esa copia.
- **Ruta nueva para todas las descargas: el documento de trabajo del mismo estudio.** El DOI de ese artículo no llevaba a ninguna copia que abriera, y
  estaba abierto en la serie de un instituto, registrado como otro trabajo. Es la última ruta, con los mismos autores y casi el mismo título, y la
  identidad se comprueba igual. Probada sobre los 14 artículos de 40 que la
  corrida de teletrabajo no pudo bajar, no consiguió ninguno: sirve para trabajos que circulan antes como documento de trabajo, no para todos.
- **Se dice qué versión se leyó.** `arxiv_copies` pasa a `other_versions_read` y suma los documentos de trabajo: la página que se cita es de esa copia.

**La misma pregunta, repetida:** 3 minutos y medio y 0,38 USD. El estudio entró, dos lectores lo compararon con las 7 afirmaciones, y la respuesta dijo
que las dos centrales seguían discutidas y que el lado en contra ahora tenía un estudio con datos de trabajo reales. Se citó la versión de 2021; la
preferencia por la de la revista es posterior y se probó solo en la lista de candidatos.

**Y otra vez la pregunta de siempre, en una sesión nueva:** 53 segundos y 0,12 USD, los mismos estudios que la primera vez, con el nuevo del lado en
contra y un solo año por trabajo. En la prueba anterior de «otro día» el agente tenía además una nota de su propia memoria; en esta se le quitó.

**El párrafo ya escrito, rehecho con ese estudio:** 8 minutos y 1,25 USD. Puso el estudio nuevo del lado en contra, separó a los que hallaron lo
contrario de los que no hallaron diferencia, avisó que de uno se leyó el documento de trabajo y que a dos referencias les falta la revista (la
corrida es anterior a guardarla). Lo que EZ sigue sin hacer: pesar la calidad de cada estudio. Un experimento y una encuesta de una revista poco
conocida entran igual en la cuenta de «cuántos lo hallaron», y eso lo tiene que mirar la persona.

## 2026-12-28 — Qué clase de estudio es cada uno

EZ decía «lo hallaron 7 y no lo hallaron 4», y un experimento con sorteo contaba igual que una encuesta de opinión. Ahora un lector económico dice una sola vez por
artículo qué hicieron los autores (`packages/ez/design.py`: síntesis, experimento al azar, experimento, comparación, encuesta, entrevistas, modelo o revisión), a quiénes
y si lo que comparan se midió o es lo que responden las personas. Se pregunta solo de los que hallaron algo, junto con la confirmación, y queda en el proyecto.

- **No es una nota.** No cuentan la revista ni los autores, y las clases ordenan pero no suman: cuánto vale cada una lo decide quien escribe la tesis.
- **Se comprueba.** La frase tiene que estar en su página. Un «experimento al azar» cuya frase no habla de sorteo se rechaza, y una «síntesis» que no dice cómo buscó
  queda como revisión. Una cifra que no está en el resumen ni en la frase se quita. Lo que falla dos veces queda «sin clasificar» y no frena la respuesta.
- **Se usa.** `study` en cada estudio, `by_study` por lado y `caution`, que dice lo que esos estudios no permiten decir (nadie lo midió, ninguno lo sorteó, lo sostiene
  uno solo, un lado midió y el otro preguntó). Va en la respuesta, el informe, el material de `ez draft`, el lector que compara cada oración y la traza del párrafo.
- Lo afirmado antes de este cambio se pregunta al mirar el proyecto sin corrida (`ez support --project <p>`) o al volver a `ez support <corrida>`.

**Con los 17 estudios de teletrabajo que hallaron algo** (Haiku; tres vueltas mientras se corregía el encargo, 0,28 USD; la segunda, con el encargo casi final, 0,09 USD y 41 s): las 17 clases coinciden con lo que dice el
resumen de cada artículo, después de que la comprobación bajó a revisión una falsa síntesis. Lo miró quien hizo el cambio, sin lector a ciegas. En la afirmación principal quedó
a la vista lo que la cuenta escondía: a favor hay un experimento con sorteo y una encuesta, y otras cinco encuestas lo hallaron solo en parte; del otro lado, un experimento
con sorteo y una comparación no vieron efecto y otra comparación halló lo contrario. En tres artículos la cifra de personas quedó «sin confirmar».

**El párrafo, escrito tres veces por un agente nuevo que solo tenía la guía** (Sonnet; el mismo pedido, 7 a 10 minutos y 1,25 a 1,31 USD cada vez). La clase de estudio llegó al texto desde
la primera, y el lector que compara frenó dos mal puestas («asignación aleatoria» a una comparación, «encuesta» a una revisión). Cada vuelta mostró algo que causaba EZ:

- **Repetía un estudio.** Con «aumenta» y «disminuye» afirmadas por separado, `check` exigía contar al mismo dos veces. Ahora reconoce los dos lados de una pregunta
  (`opposite`: al menos dos estudios leídos para ambas, y todos con el papel cambiado).
- **No dejaba decir a cuántos estudió.** La cifra de la ficha, ya comprobada, ahora vale en el texto.
- **Tres párrafos en vez de uno.** La guía pide uno, de 150 a 250 palabras, con lo que responde la pregunta.
- **Perdía el aviso.** El material medía 43.000 caracteres, no entraba en una respuesta de la herramienta y el agente lo recortaba con un script suyo, sin `study` ni `caution`.
  Mide 26.600: la ficha va una vez por artículo y reemplaza al resumen, y de quien lo toma de otro va solo de quién.
- **«Una encuesta halló un aumento».** `caution` separa ahora, dentro de un mismo lado, a los que midieron de los que preguntaron.
- **«Dos estudios no hallaron diferencias», y eran tres.** Un párrafo tiene que elegir, pero no en silencio: `left_out` dice, antes de comparar y al entregar, qué estudios que
  hallaron algo sobre lo mismo no se nombran, los que más prueban primero. Queda también en el informe. El aviso solo no alcanzó: el agente pasó la lista y dejó
  «dos estudios», así que `check` rechaza un número que no cuenta a todos los que hallaron lo mismo.

**En otros dos temas, contra una clave a ciegas** (41 artículos: 16 sobre asistentes de IA y programadores, 25 de nanofluidos; la clave la escribió Opus con las mismas hojas y sin ver
las respuestas de Haiku). La primera medición dio 37 de 41 clases iguales y mostró qué corregir; las reglas se ajustaron con estos mismos artículos, así que la final no es de datos nuevos:

| | Primera | Con las reglas de hoy |
|---|---|---|
| Misma clase que la clave | 37 de 41 | 36 de 41 |
| Medido o preguntado, igual | 40 de 41 | 38 de 41 |
| Experimentos con sorteo reconocidos | 6 de 7 | 7 de 7 |
| Llamados «con sorteo» sin serlo | 0 | 0 (1 en una vuelta intermedia, que ahora se rechaza) |

- **El sorteo de otro.** «Cui et al. (2024) estudió… compararon desarrolladores asignados al azar» hizo un experimento de una comparación. Una frase que viene de contar otro trabajo ya no
  sirve de prueba (`of_others`).
- **Una simulación como experimento.** Si el resumen habla de simular y no de medir, se rechaza.
- **A cuántos.** EZ busca dónde dice el artículo cuántos participaron (`HOW_MANY`), se lo muestra al lector y acepta esa cifra. De los 13 estudios sobre personas quedan dos sin confirmar.
- **Vueltas perdidas.** La frase se busca en todo el artículo aunque falte la página, y con menos rigor en la copia: lo que se guarda es siempre el texto del artículo.

Lo que sigue fallando: un modelo con datos ajenos quedó como experimento, y en uno con diarios de los participantes se dio por medido lo que respondieron. Costó 0,32 USD y unos 2 minutos y medio en dos vueltas.

## 2026-12-29 — Aprobar le cuesta al lector: cómo salió cada resultado y quién dice cada causa

El párrafo citado se probó en un segundo tema (asistentes de IA y programadores, 16 artículos; agente nuevo que solo tenía la guía, Sonnet). El primero pasó todos los controles y tenía dos cosas
que ningún estudio decía: «otros experimentos y comparaciones hallaron también reducciones», sin citar a ninguno, y «parte de esta variación se explica por los costos propios del uso». La hoja
ya le pedía al lector que objetara eso, y contestó «fiel». Es el mismo defecto en los dos controles: **si aprobar es una palabra, el lector aprueba sin mirar.**

- **Un grupo de estudios cita al menos a dos** (`GROUP`). Lo rechaza EZ, sin lector. En los párrafos ya escritos no marca ninguna otra oración con citas.
- **Una causa o una conclusión se pregunta aparte** (`EXPLAINS`, línea «por qué» de la hoja) y solo pasa con la frase del estudio que la da, copiada y buscada en sus páginas (`reason_given`). Sin cita se
  rechaza. El mismo lector, en la misma hoja, puso «fiel» a la oración entera y «no» a esta línea.
- **Confirmar un hallazgo pide decir cómo salió, qué se midió y en quién.** Los 32 hallazgos del tema estaban confirmados con un «sí»; al tener que escribirlo cayeron, entre otros, los segundos que
  tardó *un programa* en reparar código, citados como lo que le cuesta a otro programador, y una advertencia sobre novatos que nadie midió. En teletrabajo objetó 3 de 17, y las tres con razón.
  Una primera versión descartaba las encuestas por no ser mediciones: valen, y se dice que es lo que respondieron.
- **La clase es del artículo; el resultado puede no salir de ahí** (`came_from`, `design.of_quote`, `here`). Un 30,7 % se contaba entre los experimentos al azar y venía de la fase de la que sus autores dicen
  que no fue sorteada y no permite hablar de causas. También un 90 % de encuestados figuraba como medido. En esos casos no vale la cifra de personas del artículo entero (151, y en esa fase 76).
- **Lo confirmado antes con un «sí» solo se vuelve a preguntar**, una vez, al mirar el proyecto.
- El código de la oración entera va pegado a su oración: lejos, un lector le puso a una el defecto de la siguiente y el agente borró la apertura. La guía pide ahora una primera oración que responda.
- Un marker al comienzo de una oración ya no se pasa a la anterior: se rechaza y se dice cómo nombrar al estudio.

El último párrafo (196 s y 0,52 USD, contra 206 s y 0,46 USD del primero) abre con la respuesta, separa los dos lados, llama observacional al que lo es y no da causas. Confirmar de nuevo los hallazgos del tema
costó 0,63 USD y 6 minutos y medio, una sola vez por proyecto.

**Lo que no se sabe.** Todo se ajustó y se miró con estos dos temas y lo revisó quien hizo el cambio, sin lector a ciegas. El lector que compara oraciones no vio el 151 en dos lecturas: lo frena la regla, y
solo cuando quien confirma dijo que esa parte no se sorteó. Si dice «sorteo» de algo que no lo fue, pasa.

## 2026-12-29 — Conseguir los artículos centrales

Una auditoría independiente (rama `claude/auditoria-independiente-2026-12-29`) fijó antes de correr nada once artículos que no podían faltar, en dos temas nuevos, y EZ no leyó ninguno. En el tema de alquileres
turísticos los había encontrado y elegido a los cinco: fallaba conseguirlos, y nadie sabía que eran los centrales.

- **Los centrales se reconocen por sus citas** (`mark_central`, `cited_by_included`). Es clave lo que cita al menos un tercio de los artículos que entraron. En ese tema la regla da exactamente los cinco de la
  auditoría; el agente había marcado tres. En la segunda ronda van primero los que citan tres o más: uno citado por tres había quedado en el puesto 72, con lugar para 40.
- **Primero EZ baja, después el agente busca, y recién entonces se le pide a la persona.** `NEEDS_KEY_PDFS`, que pedía antes de intentarlo, se eliminó con sus dos archivos y su memoria de lo ya pedido. En su lugar
  `NEEDS_COPIES` le pide una sola vez al agente que busque copias legales en la web, y `ez continue --copy "<id>=<url>"` las baja y comprueba que sean ese artículo. No se aceptan los sitios que
  reparten artículos sin permiso.
- **CORE se reserva para los centrales.** Sin clave responde unas diez preguntas cada diez minutos, y se gastaban en cualquiera de los cuarenta. Se respeta la fecha que da para volver.
- **Repositorios DSpace 7.** Su página la completa un script y a veces anuncia la dirección de un servidor interno: EZ pide el archivo a la vía pública del mismo repositorio (`repository_files`).
- **Lo que falta se dice.** `ez draft` y el archivo del párrafo nombran los centrales que nadie pudo leer (`key_not_read`).
- **EZ no abre ventanas en Windows** (`process.start_alone`). Los trabajos largos salían con `DETACHED_PROCESS`: sin consola que heredar, el Python del entorno virtual abría una, encima de lo que la persona
  tuviera en pantalla completa.

**Resultado en ese tema: de cero a tres de cinco**, comprobados en la primera página de cada PDF. Uno bajó solo y dos los encontró un agente nuevo (Sonnet) que solo tenía la guía. Faltan dos: un sitio con el
certificado roto y otro con captcha, que no se saltean. La búsqueda del agente costó 1,58 USD y 8 minutos, con veinte búsquedas; por eso la guía ahora pone un tope de dos por artículo, que no se volvió a medir.

**La cifra de un borrador no se da como la del artículo** (`published`, `EARLIER`, `SERIES`). Con los tres nuevos, el párrafo de alquileres escribió que las ordenanzas de Los Ángeles bajaron los alquileres un 3 %,
que es de la versión de 2019; la publicada dice 2 %. Es el error de la auditoría (0,6 por 0,23 a 0,37), y en los dos casos EZ ya tenía guardado el resumen publicado. Ahora, si lo que leyó es otra versión, una cifra
que no está en ese resumen se rechaza y se muestra lo que dice: se escribe la publicada, se aclara que es de una versión previa o se saca. El lector que compara ve las dos. Una copia cuenta como otra versión si no trae
impreso el DOI de la publicación y además la encontró el agente, el índice dice que es la enviada o su primera página dice que es de una serie de documentos de trabajo. También se rechaza un marker puesto como sujeto
en medio de una oración, que salía «(Autor, 2021) muestran».

Con eso, el mismo agente corrigió su párrafo en 3 minutos y 1,05 USD: 2 % en Los Ángeles, 0,23 a 0,37 unidades en Berlín. **Cita tres de los cinco imprescindibles, antes ninguno, y nombra los dos que faltan.** La regla mira
cifras: lo que un borrador dice con palabras y la publicación cambió no lo ve.

**«Síntesis de estudios» tiene que decir que reúne estudios** (`GATHERS`). Uno de los centrales, con datos propios de todo Estados Unidos, había quedado como síntesis porque su frase hablaba del índice de búsquedas de Google.

**El lugar donde alguien trabaja no es un autor** (`presenter.signers`). Un artículo de cuatro personas se citaba «Poznań Univeristy of Economics and Business, Poland et al.»: su revista registró en Crossref la dirección de cada
una como un autor más. No es raro. Buscando nombres de instituciones aparecieron 3882 obras que mezclan personas e instituciones; la regla saca 3816 nombres de lugares de trabajo, deja 203, casi todos consorcios,
colaboraciones, grupos y sociedades, y no pierde a ninguna persona. Si no firma ninguna persona, la institución queda: puede ser la autora de un informe. Y si la revista registró solo el departamento y el índice donde EZ
encontró el artículo tiene a las personas (`only_workplaces`), se citan ellas. Vale para la cita, las referencias, BibTeX, RIS, las notas y la comprobación de la primera página, también con lo que ya estaba guardado: de 551
obras de los proyectos de prueba cambiaron las tres que estaban mal. Lo que no resuelve: si ningún índice nombra a las personas, sigue saliendo la institución; y una institución sola al lado de una persona, sin coma ni
palabra que diga que es un lugar de trabajo, se deja, porque puede firmar.

**La validación corre los módulos de a cuatro** (`scripts/validate.py`): 6 minutos en vez de 12. Con la computadora ocupada se quedaba sin tiempo sin que fallara nada.

**Lo que no se sabe.** Si el resumen publicado no trae cifras, o el índice lo tiene cortado, la comparación no puede hacerse y solo queda el aviso de que se leyó otra versión. En el tema del hormigón los tres centrales que da la regla siguen sin copia en los índices, y ahí no se probó la búsqueda en la web. La regla del tercio se eligió mirando estos dos temas.
