# Preguntarle a tu propia bibliografía: qué se midió (2026-12-25)

## Resultado

1. EZ no contesta mejor que un agente común con los mismos PDFs. En 306 artículos y 18 preguntas, con tres corridas de cada
   lado, los dos distinguieron siempre lo que no estaba, y ninguno citó una frase fuera de su página.
2. La medición encontró que EZ callaba resultados contrarios en 4 de sus 35 respuestas con contenido; el agente común, en
   ninguna de 36. La causa era la búsqueda y se corrigió. Con el primer arreglo quedó 1 de 36, y las tres preguntas donde
   había pasado se repitieron con la versión final: las 9 respuestas muestran los dos lados.
3. La ventaja está al volver. En una conversación nueva, EZ contestó cuatro preguntas en 74 s de promedio y el agente
   común en 123 s, con 24 % menos de tokens. La cifra anterior, 22 s contra 51 s, era de una corrida y no se sostuvo.
4. Los errores de traducción o paráfrasis ahora se pueden detectar. Un segundo lector económico encontró los 30 errores
   puestos a propósito (15 por lectura, dos lecturas) y objetó 2 de 30 afirmaciones correctas. Lo que nadie revisó
   aparece marcado en la página.
5. La lista de obras muy citadas que no están en la carpeta es confiable después de corregirla: no puso ninguna que ya
   estuviera. Un agente común hace la misma lista igual de bien, en unos 2 minutos y 137.000 tokens. EZ la entrega en
   segundos y sin gastar tokens, sin que haya que pedirla.

## Comparación con 306 artículos

Los artículos son PDFs de acceso abierto sobre práctica de recuperación y espaciada. De las 18 preguntas, 12 tienen
respuesta en ellos y 6 son vecinas que no la tienen (derecho, tartamudez, cafeína, dislexia, ciegos, y cuestionarios
gamificados, de los que solo hay un protocolo sin resultados). En 6 de las 12 los artículos se contradicen. La clave se
escribió antes de ver las respuestas. Todos los agentes usaron Sonnet, sin web y con el mismo encargo, que pedía decir
cuándo los artículos no coinciden.

Las respuestas con contenido las corrigieron dos lectores independientes (Opus y Sonnet), a ciegas y mezcladas, con el
texto de los artículos. Donde hay dos números, son uno por lector.

| | Agente común | EZ, antes | EZ, primer arreglo |
|---|---:|---:|---:|
| Preguntas sin respuesta dadas por respondidas | 0 de 18 | 0 de 18 | 0 de 18 |
| Preguntas que quedaron sin registrar | 0 de 54 | 1 de 54 | 0 de 54 |
| Frases citadas que están en su página | 126 de 126 | 99 de 99 | 113 de 113 |
| Respuestas que callan un resultado contrario | 0 y 0 | 1 y 3 | 1 y 1 |
| Respuestas con alguna afirmación inexacta | 3 y 2 | 0 y 1 | 1 y 4 |
| Tokens por corrida, promedio | 247.242 | 209.402 | 228.097 |
| Segundos por corrida, promedio | 251 | 232 | 248 |

En una corrección anterior de las mismas respuestas, solo con las dos primeras columnas, los lectores marcaron además otra
omisión grave de EZ; por eso el total es de 4 respuestas distintas. Los lectores no coincidieron en todas, así que las
diferencias de uno o dos casos no significan nada. En 16 frases del agente común la letra difería por ligaduras o guiones
del PDF; se cuentan como correctas.

## Por qué callaba, y qué cambió

EZ buscaba pasajes por palabras y se quedaba con diez. Un estudio contrario que lo dice con otras palabras no aparecía: de
los artículos pertinentes (la unión de lo citado por todos y la clave) los pasajes alcanzaban 59 de 117. Ahora `ez find`
ordena además los artículos por su título y resumen, y entrega los 15 más cercanos con lo que concluyen: 98 de 117. Se
midió sobre las mismas preguntas que mostraron el problema, así que en otras puede ser menos.

La respuesta registrada dice qué artículos cercanos quedaron sin citar, y la persona los ve en su página. Si uno es una
revisión o un metaanálisis, el agente recibe la instrucción de leerlo antes de entregar: el caso que quedaba después del
primer arreglo era un metaanálisis encontrado y no usado. EZ también nombra las preguntas que se buscaron y no se
registraron. Las 9 respuestas repetidas con la versión final las leyó Claude, no los lectores a ciegas.

## Volver a preguntar en otra conversación

Cuatro preguntas: dos iguales, una dicha con otras palabras y otra vecina que no está. Tres corridas por caso. Al agente
común se le dejaron en dos de ellas los archivos de su conversación anterior.

| | Agente común | EZ, antes | EZ, final |
|---|---:|---:|---:|
| Tokens, promedio | 159.670 | 148.002 | 120.947 |
| Segundos, promedio | 123 | 111 | 74 |
| Segundos, cada corrida | 98, 128, 142 | 101, 100, 131 | 53, 54, 116 |

Antes del arreglo el agente rehacía lo guardado, porque las instrucciones le hacían mandar formulaciones y EZ lo tomaba como
un pedido de buscar de nuevo. Ahora lo guardado se sirve igual, y una pregunta dicha con otras palabras se reconoce por
los artículos cercanos que comparte. En la corrida de 116 s el agente decidió ampliar respuestas ya guardadas. Los tokens
incluyen el arranque del agente, que no se midió por separado.

## Errores al traducir o resumir

Cada afirmación termina con el número de su frase, y la página las muestra juntas. EZ rechaza por su cuenta un número que
no está en esa frase. Lo demás necesita un lector: `ez check` entrega los pares sin la pregunta, y la página dice qué no
tiene segunda lectura y qué fue objetado.

Se probó con Haiku sobre 39 afirmaciones reales y 30 escritas para la prueba, 15 correctas y 15 con un error, entre ellos uno
real de EZ («terms» traducido como «trimestres»). Con solo la frase y el final del resumen, objetó 16 de las 39 reales, casi
todas porque el dato estaba en otra parte del mismo artículo. Con el título y el resumen completos, dos lecturas encontraron
15 de 15 errores cada una, objetaron 1 de 15 correctas cada una, y 2 y 3 de las 39 reales. Una de esas objeciones es
acertada: la respuesta decía «no solo en procedimientos» y la frase no.

Los errores los escribió Claude y son claros. Uno sutil puede pasar.

## Las obras que muchos citan y no tienes

EZ arma esta lista leyendo las referencias de todos los artículos de la carpeta. Se comparó con las referencias
estructuradas que publica PubMed Central de los mismos artículos, no con el PDF.

La primera versión solo reconocía títulos precedidos por el año entre paréntesis. En los 133 artículos de la carpeta grande
que usan otro estilo, los numerados entre ellos, encontró 0 obras de 188. Se rehízo para leer cualquier estilo y se probó en
otras dos carpetas, de medicina, donde la mayoría de las listas son numeradas.

| | Práctica de recuperación (306) | Apnea del sueño (54) | Dolor lumbar (36) |
|---|---:|---:|---:|
| De las 12 obras más citadas, reconoce ahora | 12 | 12 | 11 |
| Reconocía antes | 12 | 9 | 3 |
| De las 12 que muestra, están de verdad entre las más citadas | 11 | 12 | 10 |
| Que ya estaban en la carpeta | 0 | 0 | 0 |
| Repetidas | 0 | 0 | 0 |
| Citas contadas en esas 12, contra las reales | 619 y 643 | 108 y 108 | 101 y 94 |
| Tiempo, con los PDFs ya cargados | 4 s | 0,6 s | 0,7 s |

La carpeta de dolor lumbar se corrió primero sin ajustar nada para ella y ya reconocía 10 de 12. Después se ajustó la regla
mirando también esa carpeta, así que los números finales de las tres son algo optimistas. En 40 carpetas al azar de 30 y 60
artículos tomadas de la grande hubo una obra repetida y ninguna que ya estuviera, sobre 480 listadas; 6 tenían dos citas reales
y no tres. «Entre las más citadas» incluye los empates en el puesto 12.

La obra más citada que falta en la carpeta de dolor lumbar, «Non-specific low back pain» (13 citas), no aparece: el título es
corto y se confunde con la frase suelta. EZ prefiere callar una obra a dar por faltante una que está, y la página lo avisa.

Pertinencia: las 36 obras mostradas tratan el tema de su carpeta o son un instrumento o una clasificación que ese campo usa.
Lo juzgué yo por el título, sin un segundo lector. Ser muy citada no la hace necesaria para una tesis en particular.

Un agente común hace la misma lista igual de bien. Con Sonnet y el encargo de cuidar repetidas y presentes:

| | Agente común, 54 artículos (3 corridas) | EZ, 54 | Agente común, 306 (1 corrida) | EZ, 306 |
|---|---:|---:|---:|---:|
| Entre las más citadas, de 12 | 12, 12 y 12 | 12 | 10 | 11 |
| Ya en la carpeta o repetidas | 0 | 0 | 0 | 0 |
| Citas atribuidas a un artículo que no la cita | 1, 1 y 1 | 2 | 37 | 12 |
| Tiempo | 123 s de promedio | 0,6 s | 318 s | 4 s |
| Tokens | 137.377 de promedio | 0 | 127.117 | 0 |

La diferencia es de costo y de esfuerzo, no de calidad: la lista sale sola al cargar la carpeta y se actualiza al sumar
artículos. Con una sola corrida en la carpeta grande, el 10 contra 11 no dice nada.

## Autor y año, y Windows

En Naza-PC, con Windows y Crossref real, sobre 30 PDFs: 23 s de carga, 2 s por búsqueda, pasan los tests, y los acentos y los
enlaces a la página del PDF funcionan. En los 22 con ficha, autores, título y DOI coincidieron con los del artículo. En 4
hay dos fechas, en línea y de volumen, y EZ usaba la primera; ahora prefiere la impresa cuando Crossref la trae.

Los otros 8 entraron sin autor ni año. En 5 el DOI estaba impreso más abajo de donde EZ confirmaba; en uno estaba cortado por
un guion, y en otro se tomaba el del material suplementario. Los tres motivos están corregidos y en los 306 artículos, con
fichas simuladas, quedan 17 sin ficha donde antes había 38. El octavo tiene un DOI que Crossref no registra. 

Repetida la prueba en Naza-PC con los mismos 30 PDFs y las correcciones, 29 entraron con ficha, contra 22 antes. En los 29,
autores, título y DOI son los del artículo, y el año es uno de los que publica (en 4 hay dos, en línea y de volumen). El
que falta es el del DOI que Crossref no registra: EZ lo guarda con el nombre del archivo y lo informa. La instalación tardó
62 s, más 3 s de clonado; la carga, 25 s. Las correcciones se hicieron mirando los fallos de estos mismos PDFs, así que con
otra carpeta la proporción puede ser menor.

## Tamaño

En Linux, 306 PDFs se cargan en 37 a 45 s con fichas simuladas, una búsqueda tarda 3 a 5 s y todo ocupa 366 MB.

## Qué no permite afirmar

1. Las preguntas las escribió Claude, que también construyó EZ, y son de un solo tema (la lista de obras faltantes
   se probó en tres). Tres corridas por caso no alcanzan para dar por real una diferencia chica.
2. El agente común tenía terminal. No se midió un chat con PDFs adjuntos ni NotebookLM, que es lo que usa la mayoría del
   público buscado.
3. No se probó con PDFs escaneados ni con la bibliografía de un tesista.
4. Que no haya habido preguntas ausentes dadas por respondidas en 18 intentos no prueba que no ocurra.

## Qué se puede decir de EZ

Que toda frase citada está en su página, porque si no, no entra. Que lo preguntado queda guardado, se vuelve a comprobar y
sale más rápido la próxima vez. Que muestra qué artículos cercanos no usó y qué afirmaciones nadie revisó. Que arma un mapa
con las obras que varios artículos citan y no están en la carpeta, sin gastar tokens ni tener que pedirlo.
No se puede decir que contesta mejor que un agente común, ni que su lista de obras faltantes sea más exacta.
