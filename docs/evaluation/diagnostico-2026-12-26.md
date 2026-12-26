# Por qué EZ no supera a un chat común: diagnóstico de causas raíz (2026-12-26)

Etapa 1 del encargo del 26 de diciembre: diagnosticar sin editar código. Este documento es lo único que se escribió en
el repositorio. Las mediciones nuevas se hicieron en un contenedor Linux, sobre una copia del repositorio instalada en
un entorno aparte, con datos propios y sin tocar ninguna instalación ni ninguna cuenta. El material de trabajo (corpus,
clave, respuestas y bitácoras) quedó fuera del repositorio, porque este documento era lo único que se podía escribir;
hay que fijarlo en la etapa 2 si se quiere repuntuar.

**Correcciones hechas al armar el plan, el mismo día.** El texto de abajo ya las incorpora.

1. Decía que el corpus nuevo era de otra disciplina. No lo es: comparte el tema, etambutol, con el banco sobre el que
   se ajustaron las reglas en diciembre. Son otros artículos y otro foco (resistencia clínica de *M. tuberculosis*),
   pero no una prueba en un tema independiente.
2. Decía que EZ no guarda nada por artículo. Existe `ez curate`, que le hace a NotebookLM seis preguntas fijas por
   fuente (`knowledge.py:119-126`). Deja prosa citada, no campos comparables, y el camino de PDFs propios no la usa.
3. No miraba si alguien ya vende la tabla por artículo. Según el buscador, Elicit la hace con la frase de cada celda y
   NotebookLM tiene tablas de datos desde diciembre de 2025. No pude abrir sus páginas desde esta red.
4. Decía que el sesgo de quien construyó EZ no aplicaba. Sí aplica: EZ lo construyó Claude y esta prueba también.
5. Estimaba el costo de leer por el largo del texto. Medido, cuesta entre tres y cuatro veces más.

El plan que sigue a este diagnóstico está en [plan-matriz-2026-12-26.md](plan-matriz-2026-12-26.md).

## 0. El veredicto, antes del detalle

1. En su diseño actual, EZ no puede contestar mejor que el mismo modelo con una terminal y los mismos PDFs. No es un
   problema de ajuste: EZ no le agrega capacidad de lectura al modelo que responde, se la acota. El agente lee lo
   que EZ le entrega, que son a lo sumo 10 pasajes y 15 artículos por pregunta, mientras que un agente con terminal
   recorre la carpeta entera. Las garantías de EZ (frase en su página, número dentro de la frase, «no está» con dos
   búsquedas) cuidan errores que ese agente ya no comete. En la prueba nueva, el agente común armó su propio
   verificador de citas sin que nadie se lo pidiera, y sus 184 citas están en su página.
2. La medición nueva, sobre artículos distintos de los usados para ajustar EZ aunque del mismo tema, repite el
   resultado del 25 de diciembre y lo empeora. EZ tardó casi el doble (698 s contra 367 s), gastó un 9 % menos de
   tokens y fue menos completo en las preguntas que piden recorrer todos los estudios: 34 de 52 artículos con el
   dato contra 45 de 52. Para no quedarse corto, el operador de EZ tuvo que rodear `ez find` con más de 200 llamadas
   a `ez pdf` y un script propio.
3. Hay un lugar donde EZ puede ganar, y coincide con la hipótesis A: las preguntas que exigen leer cada artículo
   y no se resuelven buscando una palabra. Ni un chat con recuperación por fragmentos ni un agente que busca con
   grep recorren de verdad 100 o 300 artículos. Eso exige otra unidad de conocimiento, la fila por artículo con su
   frase, y no la respuesta por pregunta que EZ guarda hoy. No está medido que gane; está medido que lo de hoy no
   gana.
4. Lo que más se trabajó en diciembre (el veredicto léxico `corpus_fit`, la ubicación fina de páginas en las
   respuestas de NotebookLM, el journal) no toca el objetivo. Sobre el corpus nuevo, `corpus_fit` declaró
   **ausente** el tema central de la carpeta y **cubiertas** dos preguntas vecinas. La guía del operador le manda
   decirle a la persona que su base no tiene el tema cuando sale `absent`.
5. La comparación que decide el objetivo, EZ contra ChatGPT o NotebookLM con los mismos PDFs, no se hizo nunca. El
   protocolo existe desde octubre (`gold_set_benchmark/a3_protocolo.md`). Sin ella no se puede afirmar que EZ
   pierde contra el público real: solo que pierde contra un agente con terminal, que es, además, el entorno del
   que EZ depende para funcionar.

## 1. Qué se hizo y qué no se pudo hacer

1. Leí `AGENTS.md`, `CLAUDE.md`, `docs/roadmap.md` (inicio y todas las entradas desde el 2026-12-24),
   `docs/development.md`, `docs/ez-host-operator.md`, `docs/agent/entrega.md`, las diez evaluaciones de
   `docs/evaluation/` relevantes para el objetivo y el protocolo A3. No leí `docs/history/`.
2. Leí el código de los dos caminos, con el detalle de la sección 3.
3. Armé un corpus nuevo: los 106 artículos que devuelve PubMed para
   `ethambutol AND (arabinogalactan OR arabinan OR embB OR Corynebacterium) AND pubmed pmc open access[filter]`,
   con el PDF y el texto que publica PubMed Central en su repositorio abierto. El texto de PMC sirvió para armar la
   clave y nunca se le dio a EZ ni a los agentes.
4. Instalé una copia del repositorio en un entorno virtual aparte, con `HOME` y `EZRESEARCH_RUNS_ROOT` en una carpeta
   propia. `ez add` copia los PDFs (`adding.py:135`, `shutil.copyfile`), así que no hubo enlaces duros hacia ningún
   otro lugar. El agente común trabajó sobre otra copia de los mismos bytes.
5. Medí el alcance de `ez find` contra la clave, corrí `ez recall` para ver su veredicto y puse a dos agentes
   (Sonnet, sin web, mismo encargo) a responder seis preguntas: uno operando EZ según `AGENTS.md` y otro con
   terminal y los PDFs.
6. No pude probar el camino de NotebookLM ni compararme con ChatGPT o con NotebookLM manual: requieren tu cuenta y
   tu permiso. Lo que digo de NotebookLM sale del código y de las mediciones registradas en el repositorio.
7. Crossref no está permitido en la red de este contenedor, así que los 106 artículos entraron sin autor ni año.
   Eso afectó cómo se ven las citas, no qué se encontró.

## 2. Lo ya medido, verificado y cuestionado

**1. Con 306 PDFs, EZ no contestó mejor que un agente común.** Lo confirma la prueba nueva, con otros artículos. El
método anterior tiene cuatro límites que el propio documento reconoce en parte. Las preguntas y la clave las
escribió el mismo modelo que construyó EZ. El tema fue uno solo. La única medida de completitud fue «calla un
resultado contrario», no la proporción de hallazgos de la clave que aparecen en la respuesta. Y el material
(preguntas, clave, transcripciones) no está en el repositorio, así que no pude volver a puntuarlo.
Confianza: verificado en el resultado, no verificable en el detalle.

**2. EZ callaba contrarios en 4 de 35, se corrigió y se repitieron solo las preguntas afectadas.** Repetir solo las
tres preguntas que mostraron el fallo mide el arreglo sobre los mismos casos que lo inspiraron. En el corpus nuevo,
la pregunta de contradicción (¿bastan las mutaciones en embB306?) salió con los dos lados en EZ y en el agente
común, así que el arreglo sobrevive en un caso fuera de muestra. Pero el mecanismo de fondo sigue: el alcance tiene
tope fijo, y en preguntas amplias se ve.

**3. Volver a preguntar: 74 s contra 123 s, con 24 % menos de tokens.** Es real y es un caché: la respuesta guardada
se sirve sin buscar. Un agente común con un archivo de notas lograría algo parecido, y en dos de las cuatro
preguntas ya lo tenía. No es una ventaja de calidad.

**4. Carga y búsqueda.** Lo confirmo en otra máquina: 106 PDFs en 20 s y `ez find` en 1,3 a 1,4 s. Las 1 a 1,3 horas
por 30 artículos con NotebookLM salen de las entradas del roadmap (175 a 214 s por fuente) y son coherentes con el
código, que manda una tanda de dos preguntas por minuto (`engine.py:1173-1195`).

**5. No se comparó con ChatGPT ni con NotebookLM.** Confirmado. La comparación está diseñada desde el 2026-10-23 y en
los dos meses siguientes el roadmap siguió creciendo sin que se corriera. Es la omisión de mayor
costo del proyecto (causa 4).

**6. La búsqueda por palabras no distingue una pregunta vecina de una respondida.** Confirmado, y peor de lo
registrado: fuera del banco donde se ajustó, el veredicto se equivoca en los dos sentidos (tabla de la sección
4.3). Pero la conclusión útil es otra. Leyendo los pasajes, el modelo distingue las vecinas sin problema: los dos
agentes resolvieron bien las dos preguntas vecinas del corpus nuevo, y en la prueba anterior ninguno dio por
respondida una ausente en 18. El problema 6 está resuelto por la lectura. Seguir ajustando umbrales léxicos es
trabajo sin retorno.

## 3. Los dos caminos, paso a paso

### 3.1 PDFs propios

1. **Carga.** `ez add` (`adding.py:86`) recorre la carpeta, valida cada PDF (`pdf.validate_pdf_bounded`) y lee las dos
   primeras páginas y los metadatos (`pdftext.py:84`, `header`). Busca hasta tres DOI impresos (`adding.py:25`) y acepta
   la ficha de Crossref solo si el PDF imprime el mismo título (`adding.py:74-77`, `acquisition.header_identity`). Si
   no, el artículo entra con su nombre de archivo. Copia los bytes, comprueba el hash (`adding.py:133-137`) y registra
   todo como una corrida con su journal (`adding.py:141-145`).
2. **Texto.** `page_cache` (`vault.py:212`) verifica el hash, extrae cada página con PDFium (`pdftext.py:24`) y guarda el
   texto en un caché por hash. No hay análisis de diseño de página: columnas, tablas y encabezados salen en el orden de
   PDFium, y no hay OCR.
3. **Mapa.** `write_page` → `chart_of` → `survey` (`answers.py:515-550`, `themes.py:67`): palabras clave impresas,
   diseños por expresiones regulares sobre el comienzo y obras citadas que no están en la carpeta. No usa modelo.
4. **Partición.** `pdf_chunks` (`vault.py:239`) corta cada página en ventanas de 70 palabras cada 45
   (`vault.py:182`) y marca lo que cae después del título de referencias o de un apéndice (`vault.py:183-184`).
5. **Búsqueda.** `find` (`answers.py:132`) puntúa con BM25 (`vault.py:277`), sin raíces ni sinónimos y sobre palabras
   ASCII de tres letras o más. Lo hace por la pregunta y por cada formulación: toma 5 pasajes por formulación con
   un máximo de 2 por artículo, los intercala y corta en 10 (`answers.py:35`, `answers.py:155-184`). Aparte, ordena los
   artículos por los primeros 4.000 caracteres de su página 1, suma las formulaciones y devuelve 15 con el final de su
   resumen (`answers.py:206-217`). Cada llamada vuelve a partir los 106 PDFs; con el caché, eso cuesta 1,3 s.
6. **Lectura.** La hace el agente anfitrión. Para ver más, usa `ez pdf --source <id> --pages N` (`local_pdf.py:157`), de a un
   artículo y con un máximo de cinco páginas por llamada.
7. **Redacción.** También la hace el agente. EZ no redacta.
8. **Verificación.** `answer` (`answers.py:316`) exige una frase literal de seis palabras o más en la página que se
   cita, fuera de las referencias (`answers.py:249-276`, `local_pdf.py:385`). Además, cada número de la afirmación tiene
   que estar en su frase (`answers.py:336-344`), la sintaxis tiene que ser «afirmación [n]» (`answers.py:291`) y un
   «no está» requiere dos formulaciones buscadas (`answers.py:347`). `check` (`answers.py:444`) arma los pares
   afirmación y frase para un segundo lector y guarda lo que ese lector diga.
9. **Guardado.** Un JSON por pregunta con su propio hash (`answers.py:47-65`) y la página HTML (`answers.py:578`).
10. **Nueva consulta.** Si la pregunta es la misma, se sirve guardada y se vuelve a comprobar cada frase
    (`answers.py:140-146`, `answers.py:381`). Si se le parece por palabras o por artículos cercanos, aparece en
    `asked_before` (`answers.py:101`). Si no, se repite el ciclo desde el paso 5. `ez recall` (`vault.py:513`) busca
    además, por BM25, en las afirmaciones de todas las corridas y en los pasajes, y emite `corpus_fit`
    (`vault.py:454`).

### 3.2 NotebookLM

1. **Carga.** `ez research` descubre y descarga (`engine.py:357`, `engine.py:681`), confirma identidades (`engine.py:852`) y
   sube los PDFs al notebook del proyecto de a dos (`engine.py:878`, `engine.py:1018`). Hay un tope de
   `max_sources` (`contracts.py:71`). Con una base mayor, `narrow_to_the_question` (`engine.py:471`) elige qué artículos
   van, con el mismo ranking léxico.
2. **Extracción, partición y búsqueda.** Las hace NotebookLM por su cuenta y EZ no las ve. Es una recuperación por
   fragmentos que no se puede inspeccionar ni ajustar.
3. **Lectura y redacción.** NotebookLM responde las preguntas del plan que escribió el agente (`engine.py:1138`). A
   cada una se le agrega el pedido de citar y de declarar lo que falta (`engine.py:40`, `engine.py:1186`).
4. **Afirmaciones.** Cada oración citada de NotebookLM es una afirmación con el pasaje que NotebookLM dio
   (`audit.py:293`). La página la calcula EZ buscando el pasaje en el PDF (`engine.py:1103`, `pages.py:61`).
5. **Verificación.** Opcional: se le pregunta otra vez a NotebookLM si sus fuentes respaldan cada afirmación
   (`audit.py:358`, `engine.py:1285`). Es el mismo sistema juzgándose a sí mismo.
6. **Guardado.** `answer.json`, el informe y el journal encadenado por hash.
7. **Nueva consulta.** Sigue `ez recall`, después `ez pdf` y después `ez ask`, que vuelve a NotebookLM.

## 4. La prueba de punta a punta sobre un corpus nuevo

### 4.1 Preguntas y clave

Escribí seis preguntas antes de mirar ninguna salida, en el castellano de una tesista, de cinco tipos. Son estas:

1. Recorrido de todos: ¿qué proporción de los aislados resistentes tenía mutaciones en embB306, según cada estudio?
2. Contradicción: ¿bastan esas mutaciones para causar resistencia, o aparecen en aislados sensibles?
3. Puntual: ¿qué efecto tiene el etambutol sobre la envoltura de *C. glutamicum*?
4. Vecina, sin respuesta con datos propios: ¿qué porcentaje de pacientes desarrolla neuritis óptica?
5. Vecina, sin respuesta: ¿las mutaciones en embB alteran la virulencia en ratones?
6. Recorrido de todos: ¿qué concentración crítica y qué método usó cada estudio?

La clave salió del texto de PMC, que nadie más usó. En la 1, son 52 artículos que tienen una oración con «306», una
cifra o proporción y una mención de resistencia o de etambutol. En la 2, 39 artículos con una oración que une 306 y
sensibilidad. En la 3, los cuatro estudios primarios sobre *C. glutamicum*. En la 4 y la 5, la ausencia de datos
propios, comprobada leyendo las oraciones. La clave es léxica y por eso es un piso: puede haber artículos con el
dato dicho de otra manera, y eso favorece por igual a los dos agentes, que buscaron con expresiones parecidas.

### 4.2 Hasta dónde llega `ez find`

Defino el alcance como la proporción de artículos de la clave que el agente recibe en una llamada:

$$\text{alcance} = \frac{\lvert (C \cup A) \cap K \rvert}{\lvert K \rvert}$$

donde $C$ son los artículos de los pasajes candidatos, $A$ los de `about_it` y $K$ los de la clave.

| Pregunta | Artículos en la clave | En candidatos | En `about_it` | Alcance |
|---|---:|---:|---:|---:|
| 1. embB306 por estudio | 52 | 7 | 12 | 14 de 52 |
| 2. 306 en sensibles | 39 | 7 | 11 | 13 de 39 |
| 3. *C. glutamicum* | 4 | 4 | 4 | 4 de 4 |
| 6. Concentración crítica | 42 (mencionan el término) | s/d | s/d | 15 de 42 |

En la pregunta 6 no guardé el desglose entre las dos listas, solo la unión. Lo que importa: con preguntas focalizadas, el alcance es completo; con preguntas de recorrido, el tope de 25 posiciones
decide el resultado, y ese tope no crece con la carpeta.

### 4.3 El veredicto de `ez recall`

| Pregunta | `corpus_fit` | Lo que dice la clave |
|---|---|---|
| ¿Qué proporción de resistentes tenía embB306? (castellano) | `absent` | Es el tema de 66 de los 106 artículos |
| ¿Qué efecto tiene sobre la envoltura de *C. glutamicum*? (castellano) | `thin` | Cuatro estudios primarios lo responden |
| ¿Qué porcentaje desarrolla neuritis óptica? (castellano) | `thin` | Sin datos propios |
| ¿Alteran la virulencia en ratones? (castellano) | `absent` | Sin datos (acierto) |
| ethambutol optic neuritis incidence | `covered` | Sin datos propios |
| embB mutation virulence in mice | `covered` | Sin datos |

`low_lexical_overlap`, la guarda del idioma, dio falso en la primera fila, así que la regla de no informar `absent` en
otro idioma no se activó. Con esta tabla, `docs/ez-host-operator.md:164-166` llevaría a decirle a la tesista que su
base no tiene el tema central de su tesis.

### 4.4 Los dos agentes

| | Operador de EZ | Agente común |
|---|---:|---:|
| Tiempo total | 698 s | 367 s |
| Tokens del subagente | 332.460 | 365.972 |
| Herramientas usadas | 73 | 56 |
| 1. Artículos citados (de la clave de 52) | 39 (34) | 55 (45) |
| 2. Artículos citados (de la clave de 39) | 16 (14) | 21 (19) |
| 3. Artículos citados (de los 4 primarios) | 3 (2) | 5 (4) |
| 4. Neuritis óptica | Sin datos propios; da el 18 % y el 1 % de la revisión como de segunda mano | Igual |
| 5. Virulencia en ratones | No está; nombra el estudio de *M. marinum* como vecino | Igual |
| 6. Artículos citados | 54 | 69 |
| Frases en su página | Todas, porque EZ rechaza las que no | 184 de 184, comprobadas por mí con `local_pdf.locate` |

Lo que cuentan las dos bitácoras explica la diferencia. El agente común extrajo el texto de los 106 PDFs, armó un
buscador por oraciones con su página y, al final, un verificador de citas. El operador de EZ usó `ez find` en las
seis preguntas, encontró que no alcanzaba para «cada estudio» y corrió `ez pdf` sobre los 106 PDFs, dos veces,
filtrando la salida con su propio script. Según su bitácora, `ez answer` le rechazó afirmaciones de a una tanda por
vez y sin decir cuál, distinguió «2» de «2.0», rechazó «MGIT 960» o «7H10» cuando la frase no los traía y le exigió
seis palabras para una celda de tabla. Una pregunta con 40 estudios obliga a escribir 40 `--quote` en un comando. La
segunda lectura de `ez check` la hizo el mismo operador, porque no tenía cómo iniciar un subagente, y la página la
muestra igual como hecha. Lo que EZ hizo bien, según la misma bitácora, fue esto: no dejar pasar un número sin su
frase, recordarle que había saltado la búsqueda de la pregunta 6 y mostrar pronto los artículos con conclusiones
opuestas.

No puntué con lectores a ciegas la exactitud de cada afirmación, y hubo una corrida por lado. Las diferencias de
completitud son grandes y van todas en el mismo sentido; las de exactitud no las medí.

## 5. Causas raíz, ordenadas por impacto sobre el objetivo

### Causa 1. EZ no agrega lectura: acota la del modelo que responde

**Cadena.** La respuesta la escribe el modelo anfitrión después de leer. Lo que lee lo decide `ez find`, que entrega
como mucho 10 pasajes y 15 resúmenes (`answers.py:35`), elegidos por coincidencia de palabras. El mismo modelo con
terminal lee lo que quiere, y con grep llega a toda la carpeta. Así que, en el mejor caso, EZ iguala al agente común
(preguntas focalizadas) y en el resto queda por debajo (preguntas de recorrido). Las verificaciones no compensan,
porque no agregan contenido.

**Síntomas que comparten esta causa.** Los 4 contrarios callados de la prueba anterior, los 34 contra 45 de 52 de la
pregunta 1, los 3 contra 5 artículos de la pregunta 3, las más de 200 llamadas a `ez pdf` del operador y el tiempo doble.

**Evidencia y confianza.** Medido dos veces, en dos corpus. La segunda medición es de una sola corrida por lado.

**Qué me haría cambiar de opinión.** Que un EZ con alcance completo (todos los artículos pertinentes llegan al
lector) siga sin superar al agente común. Entonces la causa no sería el alcance sino algo del modelo o de la
pregunta.

**Solución.** Que EZ deje de ser un recuperador de top-k y pase a garantizar el recorrido: todos los artículos de la
carpeta pasan por un filtro de alta exhaustividad y todos los que lo pasan se leen. Es la causa 2.

**Riesgo.** El costo en tokens de leer más. Está acotado en la causa 2.

### Causa 2. La unidad de conocimiento es la respuesta a una pregunta, no el artículo

**Cadena.** EZ guarda respuestas por pregunta (`answers.py:47`) y, en el camino de NotebookLM, oraciones citadas por
pregunta (`audit.py:293`). La extracción por fuente que existe, `ez curate`, depende de NotebookLM y deja prosa. El
camino de PDFs propios no guarda, por artículo, qué organismo y población estudió, con qué diseño, qué midió, con
qué método y dosis, qué encontró y qué declaró como límite, cada cosa con su frase. Sin esa fila, cada pregunta de
recorrido obliga a releer la carpeta. Las preguntas que más valen en una tesis («quién usó qué», «quién contradice a
quién», «qué no midió nadie») no tienen dónde apoyarse. Y «qué no se midió» queda prohibido por regla
(`docs/evaluation/objetivo-2026-12-24.md`, invariante 3), cuando con el artículo leído entero es una afirmación
legítima sobre lo leído.

**Por qué es donde se puede ganar.** Un chat con PDFs adjuntos y NotebookLM responden con fragmentos recuperados por
similitud, así que en una pregunta sobre 100 artículos también muestrean. Un agente con terminal recorre si la
pregunta tiene una palabra ancla («306», «critical concentration»), pero no si el criterio es conceptual: qué estudios
no confirmaron el fenotipo, cuáles atribuyen la discordancia a otro gen, cuáles no informan la concentración. Una
tabla por artículo, armada leyendo todo y comprobada frase por frase, no es lo que un chat hace por defecto. Sí es lo
que anuncian Elicit y las tablas de datos de NotebookLM, así que tienen que estar entre los rivales.

**Evidencia y confianza.** La ausencia de la fila por artículo en el camino de PDFs propios está leída en el código. Que gane es una inferencia,
no una medición. Las seis preguntas de la sección 4 tenían ancla léxica y por eso no prueban esta causa: la
favorecían al agente común.

**Qué me haría cambiar de opinión.** Que en preguntas de recorrido sin ancla, preparadas para eso, el agente común
iguale a la tabla. O que la extracción por artículo tenga tantos errores en los valores (dosis, condición, brazo del
estudio) que la tabla resulte menos exacta que la lectura dirigida. Las tablas son justo donde el texto de PDFium sale
más desordenado; las dos bitácoras lo dicen.

**Solución.** Una matriz de evidencia por pregunta, en tres pasos.

1. **Selección.** Se seleccionan los artículos con un filtro de alta exhaustividad: todos, si la carpeta es chica, o
   el título y el resumen leídos por un modelo barato, si es grande. La exhaustividad del filtro se mide contra la
   clave.
2. **Lectura.** Cada artículo seleccionado lo lee entero un lector barato y sin la conversación (un subagente
   económico). Devuelve filas con campo, valor y frase literal con su página.
3. **Verificación.** EZ comprueba mecánicamente cada frase y cada número, como hoy, y guarda la fila por artículo
   para reutilizarla.

El agente principal escribe la síntesis sobre las filas, y cada oración remite a una fila.

**Riesgos.** El costo: el corpus nuevo tiene unos $1{,}05 \times 10^{6}$ tokens de cuerpo, unos $9{,}9 \times 10^{3}$ (caracteres sobre 4) por
artículo. Medido con lectores reales, son unos $37 \times 10^{3}$ por artículo. Leerlo entero por pregunta es caro, pero se paga una vez por artículo y campo si las
filas se guardan. Otros riesgos son el error de extracción en tablas, la exhaustividad del filtro como techo real y
que la sobrecarga de la tabla no se justifique en preguntas focalizadas, que hoy ya salen bien.

### Causa 3. Las garantías de EZ cuidan errores que el rival no comete

**Cadena.** La propuesta de valor se definió alrededor de la trazabilidad: frase literal en su página, número dentro
de la frase, ausencia solo con dos búsquedas. Contra un agente con terminal, eso empata, porque ese agente ya cita
bien (126 de 126 en la prueba anterior, 184 de 184 ahora) y no da por respondida una pregunta ausente (0 de 18 antes,
2 de 2 ahora). Así que la verificación agrega fricción sin cambiar la respuesta: rechazos por formato, seis palabras
mínimas, un `--quote` por artículo, un comando de varios cientos de caracteres. Contra un chat con PDFs, en cambio,
las garantías podrían valer mucho, porque un chat no suele dar página ni frase exacta. Eso no está medido.

**Evidencia y confianza.** Medido contra el agente común. Desconocido contra ChatGPT y NotebookLM.

**Qué me haría cambiar de opinión.** Una comparación con un chat donde el chat cite páginas y frases tan bien como
EZ. Entonces las garantías no diferencian frente a nadie.

**Solución.** Conservar las comprobaciones como verificación de lo producido, no como forma de dictarlo. EZ recibe un
texto o una tabla y devuelve qué frases no están, qué números no tienen frase y qué afirmaciones no remiten a
ninguna, todas juntas y con su ubicación, en vez de rechazar de a una. Aceptar celdas de tabla con frases cortas
cuando se ubican sin ambigüedad.

**Riesgo.** Aflojar la regla del número. No hay que aflojarla: hay que informarla mejor.

### Causa 4. La evaluación no mide lo que decide el objetivo

**Cadena.** El objetivo es una respuesta «claramente mejor» que la de un chat. Las métricas que guiaron diciembre
fueron otras: acierto de `corpus_fit` sobre un banco (0,812), citas ubicadas en su página (66,9 %), segundos por
consulta, llamadas por turno, megabytes de journal. Ninguna mide si la respuesta trae los hallazgos que debería traer.
El rival elegido para la única comparación de calidad fue el más fuerte posible y no el del público. Las preguntas
las escribió quien construyó EZ, en un tema por prueba y con tres corridas. Por eso cada arreglo pudo mejorar su
métrica sin mover el resultado.

**Evidencia y confianza.** Leído en el roadmap y en las evaluaciones. El protocolo A3 está escrito desde el
2026-10-23 y no se corrió.

**Qué me haría cambiar de opinión.** Nada que pueda medir yo: es un hecho del registro.

**Solución.** Lo que pide tu etapa 2, punto 1, con dos agregados. La clave tiene que listar hallazgos por artículo y
no solo artículos. Y el rival tiene que ser el del público: ChatGPT con los PDFs adjuntos y NotebookLM manual, además
del agente común.

**Riesgo.** Es la parte cara en tiempo tuyo: preguntas reales de tu tesis y las dos corridas manuales en esos
servicios.

### Causa 5. Cada falla se corrige con una regla local y una instrucción más

**Cadena.** Cuando una medición muestra un error, se agrega un umbral, una lista de verbos, una excepción o un
`must_do`, y se lo prueba sobre los mismos datos que mostraron el error. Algunos ejemplos son la cola de 12
caracteres de `kin` (`vault.py:440`), los tramos de `in_pieces`, los verbos de ausencia y el piso de «cubierto». Casi
todos dejan además su historia escrita en la guía del operador. El resultado tiene tres partes.

1. **Instrucciones.** Unos 68 KB de instrucciones para el operador (`AGENTS.md`, `CLAUDE.md`,
   `docs/ez-host-operator.md`, `docs/agent/*.md`), es decir unos 17.000 tokens antes de mirar un dato, con mediciones
   y fechas dentro de las órdenes (`docs/ez-host-operator.md:177-184`).
2. **Recordatorio.** Un `operator_reminder` de 809 caracteres en cada JSON (`cli.py:307`), con reglas de NotebookLM y
   de esperas que no aplican al camino de PDFs propios. El operador lo marcó como gasto.
3. **Heurísticas.** Reglas que se rompen fuera de su banco, como `corpus_fit` en la sección 4.3.

**Evidencia y confianza.** Medido en el corpus nuevo para `corpus_fit`; leído para lo demás.

**Qué me haría cambiar de opinión.** Que las reglas ajustadas en el banco de etambutol rindan igual en el corpus
nuevo. `corpus_fit` no rinde.

**Solución.** Una regla nueva entra solo si mejora una métrica del objetivo sobre casos distintos de los que la
motivaron. La guía del operador se reescribe como procedimiento, sin historia, y la historia queda en el roadmap.

**Riesgo.** Perder protecciones que sí sirven. Por eso se sacan de a una y midiendo.

### Causa 6. NotebookLM está en el camino crítico por historia, no por resultado

**Cadena.** EZ nació alrededor de NotebookLM como motor de evidencia. NotebookLM recupera por fragmentos sin dejar ver
cómo, no tiene una API, vence la sesión en horas, tarda un minuto por pregunta y tiene tope de fuentes. Su
verificación es preguntarle otra vez a él mismo. Sus respuestas exigieron reubicar cada pasaje y cada página en el
PDF, que es casi todo el trabajo de diciembre sobre páginas. Lo medido de su calidad no lo pone por encima de una
lectura local: 25 de 40 afirmaciones extraídas bien respaldadas, 13 en parte y 2 no
(`experiencia-del-tesista-2026-12-24.md`), y 506 de 950 pasajes cotejados después del arreglo del 24
(`cierre-2026-12-24.md`). El camino de PDFs propios no lo usa y ya rinde igual que el agente común.

**Evidencia y confianza.** Leído en el código y en las mediciones del repositorio. No lo medí yo.

**Qué me haría cambiar de opinión.** Una comparación directa, en los mismos artículos y con la misma clave, donde la
extracción de NotebookLM (gratis en tokens) sea tan exacta como la de un lector barato del anfitrión. Entonces
convendría como motor de la causa 2, de noche y sin que nadie espere.

**Solución.** La hipótesis C, con más alcance (sección 7).

### Causa 7. Fragilidades técnicas de menor peso

1. **Identidad.** Depende de Crossref. Sin ficha, la cita es el nombre del archivo y la regla 1 de `AGENTS.md` (autor y
   año) no se puede cumplir. Lo que EZ hace en ese caso es correcto: prefiere no inventar.
2. **Comienzo del PDF.** Las heurísticas de estructura suponen que el texto de la página 1 empieza por el título y el
   resumen. Andan en la mayoría: el final del resumen se encontró en 93 de 106, el título de referencias en 103 de
   106. Pero en el único metaanálisis del corpus, PMC7554598, la página 1 empieza por la introducción, no se lo marcó
   como revisión (`answers.py:124`) y nunca se disparó la orden de leerlo antes de entregar.
3. **Idioma.** El paso de la pregunta en castellano a un corpus en inglés depende de que el operador escriba buenas
   formulaciones, porque BM25 no tiene sinónimos ni raíces.
4. **PDFs escaneados.** Quedan afuera sin OCR (`adding.py:117-118`).

## 6. Lo que no es código

**Arquitectura.** EZ es un conjunto de comandos que un agente anfitrión con terminal tiene que operar. Su rival
natural es, entonces, ese mismo agente sin EZ, y la prueba de los dos agentes muestra que ese rival ya hace solo lo
central. El público declarado, tesistas, usa ChatGPT o NotebookLM y no tiene un agente con terminal. Es una tensión
que el proyecto no resolvió: si el producto necesita Claude Code o Codex, tiene que justificarse frente a Claude Code
o Codex; si se justifica frente a ChatGPT, buena parte de la ventaja es del agente y no de EZ.

**Instrucciones al operador.** Son largas, mezclan los dos caminos y cargan historia (causa 5). El operador del
camino de PDFs propios recibió en cada respuesta reglas de NotebookLM, de esperas y de subagentes que no le servían.

**Verificaciones que agregan trabajo sin mejorar la respuesta.** Seis de ellas.

1. `corpus_fit` en `ez recall`: se equivoca fuera del banco y la guía lo convierte en algo que se le dice a la persona.
2. El rechazo de a uno de los números y las seis palabras mínimas para celdas de tabla.
3. La segunda lectura de `ez check`: hecha por el mismo agente, la página igual la presenta como segunda lectura.
4. El journal encadenado por hash como cimiento de una herramienta de una sola persona: protege contra la edición a
   mano de archivos internos a costa de buena parte de la complejidad y del tiempo de consulta medido en diciembre.
5. La verificación de NotebookLM por NotebookLM.
6. La ubicación fina de páginas en respuestas de NotebookLM: es necesaria solo porque NotebookLM no da la página.

**Propuesta de valor.** Hoy es «cada frase está en su página». Es verdad y no diferencia frente a un agente capaz. La
que podría diferenciar es «leí todos tus artículos para esta pregunta y te muestro, artículo por artículo, qué dice
cada uno, con la frase; lo que no dice ninguno también está dicho, porque los leí enteros». Esa promesa no se puede
hacer con el EZ de hoy.

**Validez de las evaluaciones.** Ya dicho en la causa 4. Agrego que las cifras de calidad de diciembre (0,812,
66,9 %) son de un único corpus, el de etambutol en *C. glutamicum*. Sobre ese corpus se ajustaron las reglas, y la
única prueba con otros artículos (sección 4.3) no las sostiene.

## 7. Las hipótesis A, B y C

### A. EZ puede ganar en preguntas que exigen recorrer todos los artículos

**El mejor argumento en contra.** Un agente con terminal también recorre cuando se lo piden: lo hizo con 54 y 69
artículos en la prueba nueva. Si la ventaja de EZ es un procedimiento, ese procedimiento cabe en una instrucción de
tres párrafos, y lo que queda de EZ es empaquetado. Además, leer cada artículo entero por pregunta cuesta del orden de
$4 \times 10^{6}$ tokens en una carpeta de 100 artículos. Los valores en tablas son lo que peor se extrae del PDF. Y muchas
preguntas de una tesis son focalizadas, donde ya hay empate.

**Mi posición.** A es la mejor apuesta que hay, con tres condiciones. Primera, la ventaja está en preguntas de
recorrido **sin ancla léxica**, y hay que probarlo con esas. Segunda, la fila por artículo se guarda y se reutiliza,
porque si no, el costo la mata. Tercera, la regla de no afirmar ausencias se reemplaza por otra: «no informado en el
texto completo leído», permitida solo cuando el artículo se leyó entero, con constancia de lo leído.

**Alternativa que conviene medir al lado.** Las fichas por artículo con un esquema fijo, extraídas una vez al cargar
(diseño, organismo, población, intervención, medidas, resultado principal, límites), y la lectura dirigida solo para
los campos que el esquema no cubre. Es más barato y peor en lo particular de cada pregunta.

### B. Dos agentes: uno conversa y otro opera EZ

**El mejor argumento en contra.** Duplica el contexto que se paga, agrega una entrega de información donde se pierde
detalle («el resumen de un resumen», que `AGENTS.md` ya advierte) y no mejora el contenido de la respuesta: separar
quién habla no cambia lo que se leyó. La separación que importa, que lo comprobado se vea aparte de la orientación y
que la orientación nunca quede guardada como evidencia, es una propiedad de los datos y de cómo se muestran, no de
cuántos agentes hay. Hoy ya se cumple a medias: lo guardado solo entra con frases ubicadas.

**Alternativa mejor.** Un solo agente conversa, y lo que muestra como evidencia lo arma EZ desde sus filas: una tabla
o una página donde cada celda viene de un registro y el texto del agente aparece rotulado como suyo. Los subagentes
se usan donde la independencia sí rinde: los lectores por artículo de la causa 2, sin la conversación, y el segundo
lector de `ez check`.

### C. NotebookLM pasa a ser opcional y nadie lo espera

**El mejor argumento en contra.** NotebookLM no cuesta tokens de tu plan, y el paso de lectura por artículo de A sí.
Si su extracción resultara buena, sería el motor gratuito de la matriz, corrido de noche, donde su lentitud no
importa. Sacarlo también deja sin uso mucho código probado.

**Mi posición.** Sí a C, y con más alcance. Para la primera versión, una persona sola con sus PDFs, NotebookLM sale
del camino por defecto y de la guía del operador. Su código se congela sin agregar nada, y se decide si se borra
después de una comparación directa: los mismos artículos, la misma clave, NotebookLM contra un lector barato del
anfitrión. Esa comparación crea un notebook en tu cuenta, así que necesita tu permiso.

## 8. Qué eliminaría

1. **`corpus_fit`, `focus`, `coverage` y `kin` como veredicto en `ez recall`** (`vault.py:454-510` y su uso en
   `vault.py:603`), con las órdenes que la guía deriva de ellos (`docs/ez-host-operator.md:156-188`). Medido dañino
   fuera de su banco. `ez recall` quedaría como búsqueda en lo guardado y en los PDFs, sin opinar.
2. **El `operator_reminder` genérico.** Se reemplaza por uno del camino en uso, de dos o tres líneas.
3. **NotebookLM del camino por defecto y de la guía** del camino de PDFs propios. El código se congela.
4. **La historia dentro de las instrucciones.** La guía queda como procedimiento.
5. **El tope fijo de `ez find` como única vía.** No se elimina la búsqueda: se agrega el recorrido completo y la
   búsqueda queda para preguntas focalizadas.
6. **El rechazo de a uno en `ez answer`.** Pasa a un informe de todos los problemas juntos, como verificador de un
   texto o de una tabla.
7. **Toda inversión nueva en el journal y en la ubicación fina de páginas de NotebookLM.** No lo borraría todavía: no
   frena el objetivo, solo no lo ayuda.

## 9. Dirección recomendada y orden de trabajo

**Dirección.** EZ se vuelve un motor local de matriz de evidencia. Carga y comprueba los PDFs como hoy. Para cada
pregunta, garantiza que todos los artículos pertinentes se lean enteros por lectores baratos sin la conversación. Cada
fila (artículo, campo, valor, frase, página) se verifica mecánicamente y se guarda para reutilizarla. El agente
principal escribe la síntesis sobre las filas y EZ muestra las filas aparte de lo que el agente agrega. Si esa
dirección no gana en la evaluación fijada, la conclusión honesta es que EZ debería achicarse a lo que el agente común
no trae: carga con identidad, verificador de citas de un texto, página para la persona y una instrucción de método.

**Orden.**

1. **Fijar la evaluación (tu etapa 2, punto 1).** Hacen falta 12 a 18 preguntas de cinco tipos: recorrido con ancla,
   recorrido sin ancla, contradicción, puntual y vecina sin respuesta. Al menos la mitad deberían ser tuyas, de tu
   tesis. La clave lista hallazgos por artículo y se escribe antes de correr nada, sobre dos corpus que no se usaron
   para ajustar: uno de otra disciplina y tu bibliografía real. El de 106 queda para desarrollo. Los rivales son el agente común, ChatGPT con los PDFs y NotebookLM
   manual, estos dos corridos por vos. Las medidas, con $F$ los hallazgos de la clave y $R$ los que trae la respuesta:

   $$\text{exhaustividad} = \frac{\lvert R \cap F \rvert}{\lvert F \rvert}, \qquad
   \text{precisión} = \frac{\lvert R_{\text{correctas}} \rvert}{\lvert R \rvert}$$

   A eso se suman los contrarios callados, las ausentes dadas por respondidas, las frases fuera de su página, el
   tiempo y los tokens. Propongo estos criterios, para discutir:

   $$\text{éxito:}\quad \Delta_{\text{exh}} \geq 0{,}15 \ \text{en recorrido sin ancla}, \quad
   \Delta_{\text{prec}} \geq 0, \quad \text{ausentes dadas por respondidas} = 0$$

   donde $\Delta$ es la diferencia contra el mejor rival. Abandono: si después de la causa 2 la diferencia en
   exhaustividad contra el agente común en recorrido sin ancla es menor que $0{,}05$, se frena A y se pasa a la versión
   achicada.
2. **Sacar lo dañino** (`corpus_fit` y sus órdenes) y medir la tasa de ausencias falsas antes y después.
3. **Recorrido completo.** El filtro de alta exhaustividad se mide contra la clave: cuántos artículos pertinentes pasa.
4. **Lectores por artículo y filas verificadas.** Medir exhaustividad y precisión contra el agente común en las
   preguntas sin ancla.
5. **Verificación como informe y página con la matriz**, con lo comprobado separado de lo que dice el agente (la forma
   útil de B).
6. **Guía del operador reescrita** para el camino local y NotebookLM fuera del camino por defecto (C).
7. **Comparación completa** contra los tres rivales y conclusión.

## 10. Intentos de refutar lo anterior, y lo que quedó sin revisar

1. **Una sola corrida por lado y un solo modelo.** Las diferencias de completitud (11 artículos en la pregunta 1, 15
   en la 6) son grandes para atribuirlas al azar, pero no tengo su variabilidad. Puede ser que el operador de EZ haya
   tardado más por aprender la herramienta y no por EZ. Su bitácora muestra que gastó llamadas en `--help`.
2. **Escribí yo las preguntas y la clave.** EZ lo construyó Claude, así que el sesgo de quien construye puede estar, y
   además el de quien sabe qué está buscando. La clave léxica favorece al que busca con grep. Por eso digo que las seis
   preguntas no prueban la hipótesis A: solo prueban que el EZ de hoy no recorre.
3. **El operador no pudo lanzar subagentes,** así que `ez check` no tuvo un lector independiente. Eso no cambia la
   completitud.
4. **Sin Crossref,** las citas de EZ salieron con nombre de archivo. Afecta la presentación, no lo encontrado.
5. **No medí la exactitud semántica afirmación por afirmación con lectores a ciegas.** Si EZ hubiera sido más exacto,
   la conclusión cambiaría de «pierde» a «pierde en completitud y quizá gana en exactitud». Es lo primero que haría la
   etapa 2.
6. **Que la causa 1 sea raíz y no síntoma de la causa 2.** Podría argumentarse que el tope fijo es un detalle y que
   la raíz es la unidad de conocimiento. Las separé porque la causa 1 tiene un arreglo barato (dejar recorrer) que
   ya iguala al agente común, y la causa 2 es lo único que puede superarlo.
7. **Quedaron sin revisar.**
   1. El camino de NotebookLM en vivo.
   2. `ez draft` y la exportación.
   3. La adquisición de artículos nuevos (`ez research` sin NotebookLM).
   4. El servidor MCP y la extensión de escritorio, que están fuera de alcance.
   5. El rendimiento en Windows.
   6. PDFs escaneados.
   7. Una carpeta en castellano.
   8. La bibliografía real de una tesis.

## 11. Lo que necesito que decidas para la etapa 2

1. Si aprobás la dirección de la sección 9, con su orden, o preferís otra.
2. Los criterios de éxito y de abandono del punto 1 de la sección 9, que propuse yo y deberías fijar vos.
3. Preguntas de tu tesis, con tu bibliografía, para la mitad del banco, y quién escribe la clave de esas.
4. Si corrés vos ChatGPT con los PDFs y NotebookLM manual sobre las mismas preguntas. Yo no tengo acceso a esos
   servicios.
5. Si autorizás la comparación entre la extracción de NotebookLM y un lector barato (crea un notebook en tu cuenta) o
   la dejamos afuera.
