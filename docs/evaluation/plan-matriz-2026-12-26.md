# Plan: de buscador de pasajes a matriz de evidencia (2026-12-26)

Plan de la etapa 2 del encargo del 26 de diciembre. Sigue al [diagnóstico](diagnostico-2026-12-26.md). **Aprobado el 26
de diciembre** en su orden, sus márgenes y el gasto de la primera vuelta, con una objeción que se incorporó en la
sección 4: un experimento sin el código no sería justo con EZ.

## 0. El plan en una página

1. **Qué se busca.** Que una pregunta sobre toda la bibliografía se conteste leyendo todos los artículos que
   corresponden, y que el resultado sea una tabla: un artículo por fila, un dato por columna y, detrás de cada dato, su
   frase y su página. La respuesta se redacta sobre esa tabla.
2. **Qué no se sabe.** Si eso le gana a un agente común al que se le explica el mismo método en tres párrafos. Si no le
   gana, construir la matriz dentro de EZ es trabajo perdido.
3. **Por eso el orden.** Primero la evaluación, después un experimento que decide sin tocar EZ, y recién entonces el
   código. El experimento puede dar tres resultados, y cada uno lleva a un producto distinto (sección 4).
4. **Lo que se arregla en cualquier caso.** Cinco defectos ya comprobados (sección 5).

| Fase | Qué produce | Se pasa a la siguiente si |
|---|---|---|
| 1. Evaluación | Preguntas, clave, rivales y criterios fijados en el repositorio | Aprobás las preguntas y los criterios |
| 2. Experimento | Una decisión entre tres rutas, sin tocar EZ | El resultado cae en una de las tres |
| 3. Reparaciones | Cinco defectos corregidos, cada uno con su medida | Cada uno mejora su medida o se revierte |
| 4. Construcción | La ruta elegida dentro de EZ | Rinde como el prototipo |
| 5. Simplificación | Guía corta y NotebookLM fuera del camino por defecto | No empeora la evaluación |
| 6. Veredicto | Comparación completa: gana, empata o pierde, y en qué | Fin |

## 1. Lo que se midió para armar este plan

Tres lectores económicos (Haiku) leyeron enteros artículos del corpus de etambutol, sin buscar por palabras. Llenaron
cuatro campos: si hubo discordancia entre genotipo y fenotipo, a qué la atribuyen, con qué método midieron y qué
límites declaran. Uno leyó un artículo y los otros dos, por separado, los mismos seis.

| | 1 artículo | 6 artículos, lector B | 6 artículos, lector C |
|---|---:|---:|---:|
| Tokens informados | 108.494 | 209.223 | 232.288 |
| Tokens por artículo | 108.494 | 34.871 | 38.715 |
| Segundos | 56 | 178 | 256 |
| Frases que están en su página | 8 de 8 | 36 de 36 | 37 de 37 |
| Filas con un número que no está en su frase | 1 | 4 | 9 |

1. **La cita literal no es el problema.** Las 81 frases están en su página, comprobadas con `local_pdf.locate`.
2. **Los hechos salen bien.** Los lectores B y C coincidieron en los seis artículos en si hubo discordancia y en el
   método usado. Los contrasté con los artículos y encontré un solo desliz: B le atribuyó a los autores
   unos puntos de corte que ellos toman de estudios previos.
3. **Los juicios salen peor.** En «límites», el lector B dio como límite del estudio tres cosas que no lo son, y C, en
   el mismo artículo donde B puso dos, dijo que no hay ninguno, que es lo correcto. En otro artículo los dos omitieron
   el cuarto límite que declaran los autores.
4. **El costo manda en el diseño.** A unos 37.000 tokens por artículo, leer 106 cuesta

   $$106 \times 36{,}8 \times 10^{3} \approx 3{,}9 \times 10^{6}\ \text{tokens}$$

   El agente común contestó las seis preguntas anteriores con $0{,}37 \times 10^{6}$. La matriz solo se justifica si se
   lee una vez y se reutiliza, o si contesta algo que el otro no puede.
5. **Buena parte del costo no es lectura.** El texto de un artículo ronda los 10.000 tokens y el lector de uno solo
   gastó 108.494. Supongo que es el arranque del subagente con todas sus herramientas. Falta comprobarlo.

Alcance: seis artículos, una sola lectura mía como control, sin ciego. Sirve para presupuestar, no para concluir.

## 1 bis. Lo que no estábamos viendo

**Una cita exacta puede sostener una afirmación falsa.** Hasta acá se comparaba quién encuentra más frases y quién las
ubica mejor. Pero los artículos también se equivocan, y una cita literal copia el error con página y todo. Pasó en las
dos corridas de la prueba anterior:

1. PMC3172039 dice en el resumen que el 19,2 % de los mutantes en el codón 306 eran sensibles. Su propio texto muestra que
   19,2 % es $10/52$, los sensibles que tienen la mutación. Los mutantes que son sensibles son $10/57 = 17{,}5\ \%$. El
   agente común copió el 19,2 %.
2. PMC4568347 informa una especificidad de 78,8 %. Con sus conteos es $136/153 = 88{,}9\ \%$; 78,8 % es $63/80$, el valor
   predictivo positivo. EZ copió el 78,8 %.
3. PMC5895860 cuenta la mutación E378A como un caso de discordancia. PMC4100706, PMC6894303 y PMC12017247, de la misma
   carpeta, dicen que esa mutación no marca resistencia. Ninguna de las dos corridas lo avisó.

**No es falta de capacidad.** Dos agentes nuevos, con solo los dos primeros artículos y una pregunta sobre esas cifras,
encontraron los dos errores sin que nadie se lo pidiera, las dos veces. Con 106 artículos y seis preguntas, no los
encontró nadie. La lectura que sigue es una inferencia: lo que falta no es inteligencia ni búsqueda, es atención por
artículo. Un agente que contesta sobre una carpeta grande nunca le dedica a cada trabajo la lectura que le dedicaría si
fuera el único. Hay una salvedad: en el control, la pregunta apuntaba justo a esas cifras.

**La apuesta.** Que EZ haga esa lectura de antemano, una vez por artículo, y guarde un expediente: qué afirma, con qué
conteos, qué cuentas no cierran y qué dicen de eso los demás artículos de la carpeta. Cada pregunta empieza con todo ya
leído y revisado. La respuesta no solo cita, también avisa: «esta cifra no la copies, el propio artículo la contradice».

**Qué parte puede hacer el código.** Un programa de prueba recalculó los porcentajes que traen su fracción al lado: 965
en 56 artículos. No cerraban 29, de los que dos son errores del programa. Quedan 27 en 13 artículos, sin revisar uno por
uno contra el PDF; varios parecen erratas menores. Los casos 1 y 2 no los detecta: exigen entender qué se divide por qué.

**Lo que probé y no dio.** Buscar citas mal hechas entre los artículos de la carpeta. Hay 111 citas internas, y en las
que traen una cifra y pude cotejar no encontré ninguna falsa.

**Lo que puede hundirla.** Tres cosas. La primera, que el agente común con método haga lo mismo si se le pide: por eso
su instrucción va a incluir «revisá las cuentas de cada artículo». La segunda, el costo: los dos controles gastaron
124.175 y 127.951 tokens para dos artículos, unos 63.000 por artículo. La tercera, los avisos falsos: si alarma de más,
nadie la lee. Ya hay herramientas que revisan cálculos y otras que revisan citas; en una búsqueda breve no vi una que lo
haga sobre la bibliografía propia mientras responde, lo que no prueba que no exista.

**Cómo se prueba.** Primero con 10 artículos de desarrollo, unos 0,6 millones de tokens, dentro de lo aprobado. Se mide
cuántos avisos son ciertos, revisados contra el PDF. Sigue si al menos el 80 % lo son y si aparece alguno que cambie lo
que una tesis escribiría. Si no, se vuelve a la matriz simple.

**Estado: sin concluir.** La prueba con diez artículos sorteados se empezó y se detuvo el mismo día, porque un filtro de
seguridad del modelo interrumpió el trabajo dos veces: una en un agente de control y otra en la sesión principal. No se
sabe qué lo activó. No hay resultado de esa prueba, ni a favor ni en contra. Hasta tenerlo, esta apuesta se apoya solo
en los casos de arriba, que no salieron de una muestra al azar.

## 2. Hacia dónde va EZ

**La promesa.** «Leí estos 45 artículos para tu pregunta. Esto dice cada uno, con su frase. Estos seis no lo informan.
Estos dos no pude leerlos bien.» Es comprobable y hoy EZ no puede hacerla.

**El recorrido de una pregunta.**

1. La persona pregunta. El agente propone qué dato se le va a pedir a cada artículo, en una a cuatro columnas, y la
   persona lo confirma. Es la única decisión que se le pide.
2. EZ mira qué artículos ya tienen esas columnas y cuáles faltan leer.
3. EZ arma lotes con el texto de los que faltan. Lectores económicos, sin la conversación, los leen enteros y devuelven
   filas.
4. EZ comprueba todas las filas juntas: frase en su página, números en la frase, artículo completo. Guarda las que
   pasan y devuelve las demás con el motivo.
5. EZ hace las cuentas: cuántos lo informan, cuántos no, cuántos dicen una cosa y cuántos la contraria. No las hace el
   modelo.
6. El agente redacta sobre las filas. Cada oración remite a una o más, y lo que agregue de suyo queda rotulado aparte.

**Lo que se conserva.** La carga (`ez add`), la ubicación de frases (`local_pdf.locate`), el guardado con su hash, la
página HTML y `ez find` para preguntas puntuales, donde ya hay empate y leer todo sería gasto.

**Cómo quedan tus tres hipótesis.** A es la apuesta y se somete a prueba antes de construir. De B se toma la separación
entre lo comprobado y lo que opina el agente, hecha en los datos y no con dos agentes: el segundo agente útil es el
lector, no el conversador. C se cumple en la fase 5.

## 3. Fase 1: fijar la evaluación

**Los corpus.** Tres, con usos que no se mezclan.

| Corpus | Artículos | Uso |
|---|---:|---|
| Desarrollo | 45 al azar de los 106 de etambutol | Ajustar todo lo que haga falta |
| Prueba A | 45 de acceso abierto, de otra disciplina | Se mira una sola vez, al final |
| Prueba B | Tu bibliografía, hasta 45 | Se mira una sola vez, al final |

Son 45 para que los rivales puedan cargar los mismos: según el buscador, el plan gratuito de NotebookLM admite 50
fuentes por cuaderno. Hay que confirmarlo en tu cuenta, y averiguar el tope de ChatGPT.

**Las preguntas.** Seis en desarrollo, diez en la prueba A y ocho tuyas en la B. De cada diez, cuatro recorren todos los
artículos sin una palabra que los delate, dos los recorren con esa palabra, dos piden quién contradice a quién, una es
puntual y una no tiene respuesta. En la B las elegís vos. Además, en cada corpus se anotan de antemano las cifras que el
propio artículo contradice y las afirmaciones que otro artículo corrige, y se mide cuántas avisa cada rival y cuántos
avisos son falsos. Los tres casos de la sección 1 bis quedan para desarrollo.

**La clave.** Es una celda por artículo y dato, con valor, frase y página, o «no lo informa». Se arma así:

1. Dos lectores independientes, de un modelo más capaz que los evaluados, leen cada artículo entero.
2. Donde no coinciden, decide el PDF abierto en esa página, tablas incluidas.
3. Vos revisás una muestra de 40 celdas. Si más de 4 están mal, la clave se rehace.
4. Después de las corridas, todo hallazgo que no esté en la clave se juzga a ciegas y, si es correcto, se agrega. Sin
   esto, la clave favorecería a la matriz, porque se arma de manera parecida.

**Los rivales.**

1. **Agente común**, con terminal y los PDFs. Es el mismo de las pruebas anteriores.
2. **Agente común con método.** Recibe además tres párrafos: leé cada artículo entero con subagentes, armá una tabla con
   frase y página, comprobá las frases, revisá las cuentas de cada artículo, redactá sobre la tabla. Es el rival que decide si EZ hace falta.
3. **EZ de hoy**, como punto de partida.
4. **ChatGPT** con los PDFs adjuntos y **NotebookLM**, en chat y con sus tablas de datos. Los corrés vos.
5. **Elicit**, si querés. Según el buscador, ya hace tablas por artículo con la frase de cada celda. Es el rival más
   parecido a lo que propongo.

**Las medidas.** Con $F$ las celdas de la clave que tienen dato y $R$ las que afirma la respuesta:

$$E = \frac{\lvert R_{\text{correctas}} \cap F \rvert}{\lvert F \rvert}, \qquad P = \frac{\lvert R_{\text{correctas}} \rvert}{\lvert R \rvert}$$

Además se cuentan los contrarios callados, las preguntas sin respuesta dadas por respondidas, las celdas «no lo informa»
que son falsas, las frases fuera de su página, los tokens y los minutos. Cada agente corre tres veces por corpus. Los
servicios que corrés a mano, una.

**Qué queda en el repositorio.** En `gold_set_benchmark/matriz/`: reglas, preguntas, clave, lista de artículos con su
identificador y su hash, encargos textuales y un puntuador con sus tests. Los PDFs no se commitean. Tu bibliografía y su
clave quedan solo en tu máquina, salvo que digas lo contrario.

**Termina cuando** aprobás preguntas y criterios. Desde ese commit no se tocan.

## 4. Fase 2: el experimento que decide

Se hace sobre el corpus de desarrollo, con un prototipo en la rama y fuera del paquete `ez`.

**Para que sea justo con EZ.** Probar solo los encargos mediría el método y no lo que agrega el código. El prototipo
tiene que traer funcionando las cinco piezas que un agente con instrucciones no tiene:

1. Comprobar todas las filas juntas y devolver las que fallan.
2. Contar por código, y no de memoria.
3. Garantizar que se leyó cada artículo, con constancia.
4. Guardar las filas y reutilizarlas en la pregunta siguiente.
5. Revisar los artículos entre sí y por dentro (sección 1 bis).

Es código descartable, sin página ni instalación. Un empate con este prototipo no se le puede atribuir a que faltaba
código. Si aun así alguien lo sostiene, tiene que decir qué pieza faltaba y qué medida movería.

1. **Abaratar el lector.** Probar un subagente que solo pueda leer y escribir archivos, y lotes de 1, 6 y 12 artículos.
   Meta: bajar de 37.000 a menos de 20.000 tokens por artículo sin perder exactitud.
2. **Correr una vez** los cuatro brazos: agente común, común con método, EZ de hoy y matriz.
3. **Repetir hasta tres veces** los brazos que sigan en disputa.

Costo estimado con las cifras de la sección 1, sin el abaratamiento: cada brazo que lee los 45 gasta unos 2 millones de
tokens y cada uno de los otros dos, unos 0,35. Una vuelta son cerca de 4,7 millones y tres, 14. Sale de tu plan. No sé
qué parte de tu cuota representa, así que después de la primera vuelta te muestro el consumo antes de seguir. En tiempo,
leer 45 artículos en lotes de seis, de a cuatro lotes, son entre 6 y 9 minutos.

**La regla de decisión.** Se aplica a la exhaustividad $E$ en las preguntas de recorrido sin palabra delatora:

| Resultado | Qué significa | Ruta |
|---|---|---|
| $E_{\text{matriz}} - E_{\text{método}} \geq 0{,}10$ y $P$ no baja más de $0{,}02$ | EZ aporta algo que una instrucción no da | **M**: construir la matriz |
| Lo anterior no se cumple y $E_{\text{método}} - E_{\text{común}} \geq 0{,}10$ | Lo que gana es el método, no EZ | **V**: EZ se achica a método, comprobador y página |
| Ninguna de las dos | Leer todo no mejora la respuesta | **Abandono** de A; se discute si EZ sigue |

Una diferencia cuenta solo si las tres corridas de un lado superan a las tres del otro. Si los dos lados fueran iguales,
eso pasaría por azar una de cada veinte veces:

$$\frac{1}{\binom{6}{3}} = 0{,}05$$

**Mi pronóstico, para que quede escrito.** Creo que la ruta V es tan probable como la M. El agente común ya mostró que se
arma solo sus herramientas. Lo que más puede inclinar la balanza hacia M es la reutilización: la segunda pregunta sobre
los mismos artículos casi no cuesta, y el común vuelve a leer. Por eso el experimento incluye una pregunta de
seguimiento en una conversación nueva, con las notas del común a su alcance.

## 5. Fase 3: cinco reparaciones que valen en cualquier ruta

Son defectos comprobados. Van de a uno, cada uno con su test y su medida antes y después. Si no mejora, se revierte.

| | Defecto | Hoy | Meta | Dónde |
|---|---|---|---|---|
| 1 | `ez recall` declara ausente un tema que está | 1 ausencia falsa y 2 coberturas falsas en 6 consultas | Ninguna, porque deja de opinar | `vault.py:454`, `cli.py:773-789`, `cli.py:855-866` |
| 2 | Las tablas que van después de las referencias se toman por referencias | 2 de 106 artículos pierden tablas | 0, sin aceptar títulos citados como hallazgos | `answers.py:83` |
| 3 | `ez answer` rechaza de a un problema y no dice en qué afirmación | El operador necesitó varios intentos por respuesta | Todos los problemas juntos y ubicados | `answers.py:316` |
| 4 | La página dice «segunda lectura» aunque la haya hecho quien redactó | No distingue | Dice quién leyó | `answers.py:440` |
| 5 | Cada respuesta repite reglas de NotebookLM y de esperas | 809 caracteres por llamada | Solo las del camino en uso | `cli.py:23`, `cli.py:307` |

Tres detalles.

1. En el defecto 1, la misma respuesta de `ez recall` lleva dos órdenes opuestas: `must_do` dice «No afirmes ausencia» y
   `next_action` dice «El corpus no menciona el tema […] Dilo así a la persona». La reparación quita el veredicto y deja
   los pasajes. `ez ask` lo usa para decidir si evita NotebookLM, así que pasa a mostrar lo que encontró y ofrecer
   `--notebook`. Hay que reescribir los tests que fijan el comportamiento actual en `test_recall.py`, `test_vault.py`,
   `test_knowledge.py` y `test_puntuar_recall*.py`.
2. El defecto 2 lo encontré armando este plan. EZ rechazaría una cita verdadera de esas tablas diciendo que está en la
   lista de referencias. El 2 de 106 es un piso: solo cuenta páginas enteras descartadas.
3. En el defecto 3 también se corrige que «2» y «2.0» cuenten como números distintos, y se admiten frases de menos de
   seis palabras cuando aparecen una sola vez en la página.

## 6. Fase 4: construir la ruta elegida

### Ruta M: la matriz dentro de EZ

Seis piezas, en este orden. Cada una se mide antes de empezar la siguiente.

1. **La fila y su guardado.** Un módulo nuevo, `packages/ez/matrix.py`, con un archivo por artículo. Cada celda guarda el
   dato pedido y su definición, el valor, una o dos frases con su página, si es hallazgo propio o citado de otro, quién
   leyó y qué páginas. El valor solo admite números que estén en sus frases, y lo demás va en una nota aparte: 14 de las
   81 filas del sondeo mezclaban las dos cosas. Medida: qué parte de las filas correctas del prototipo acepta.
2. **Los cuatro estados de una celda.** «Informado», «no lo informa», «lectores en desacuerdo» y «no se pudo leer». El
   segundo exige que se haya entregado el artículo completo, tablas incluidas. Esto reemplaza la prohibición general de
   afirmar ausencias por una regla acotada a lo leído. Medida: cuántos «no lo informa» son falsos.
3. **Los lotes.** `ez matrix plan` dice qué falta leer y cuánto cuesta. `ez matrix batch` entrega el texto y el encargo.
   `ez matrix load` recibe las filas y devuelve todos los problemas juntos. El lector se define en
   `.claude/agents/ez-lector.md`, solo con lectura y escritura de archivos. Medida: tokens por artículo.
4. **El filtro para carpetas grandes.** Hasta 60 artículos se leen todos. Con más, un lector económico mira título y
   resumen de cada uno y descarta solo lo claramente ajeno, dejando constancia. Medida: tiene que dejar pasar al menos
   el 95 % de los artículos de la clave. Si no llega, se leen todos y se avisa el costo.
5. **La segunda lectura donde hace falta.** No en todas las celdas. Va en las que sostienen la respuesta y en los campos
   de juicio, que fallaron en el sondeo. Medida: errores que atrapa contra tokens que agrega.
6. **Las cuentas, la redacción y la página.** `ez matrix show` da conteos y desacuerdos calculados por código. La
   respuesta remite a filas. La página muestra la tabla, se filtra y se exporta a CSV, con lo que agregó el agente
   rotulado aparte. Medida: contrarios callados y oraciones sin fila.

**Freno.** Si la versión dentro de EZ rinde menos que el prototipo en más de $0{,}05$ de exhaustividad, se para y se
busca la causa antes de agregar nada.

### Ruta V: EZ achicado

1. Una guía de método corta, que cualquier agente pueda seguir.
2. Un comprobador, `ez verify-text`, que recibe un texto o una tabla y devuelve qué frases no están, qué números no
   tienen respaldo y qué oraciones no citan nada.
3. La carga con autor y año, la lista de obras muy citadas que faltan y la página para la persona.

Todo lo demás se congela. Es un producto más chico, y la afirmación que lo acompaña también: ayuda a comprobar, no
contesta mejor.

## 7. Fase 5: simplificar

1. **La guía del operador.** Hoy son 67.937 bytes que mezclan los dos caminos y cuentan la historia de cada regla. El
   camino de PDFs propios pasa a tener su propia guía, de 12 KB como máximo, solo con pasos. La historia queda en el
   roadmap. Medida: la evaluación de desarrollo no empeora.
2. **NotebookLM opcional.** Sale de `AGENTS.md`, del recordatorio y del recorrido por defecto. `ez research`, `ez ask` y
   `ez curate` siguen funcionando para quien los pida. Su código se congela y no se borra.
3. **Una regla para las reglas.** Una heurística o una instrucción nueva entra solo si mejora una medida de la evaluación
   en preguntas distintas de las que la motivaron.

## 8. Fase 6: el veredicto

Se corren los dos corpus de prueba, una sola vez, con todos los rivales. Dos correctores a ciegas juzgan las celdas y las
respuestas mezcladas.

**Gana** si, en los dos corpus, supera al mejor rival en las preguntas de recorrido sin palabra delatora:

$$\Delta E \geq 0{,}15, \qquad \Delta P \geq 0$$

y además no da por respondida ninguna pregunta que no lo estaba y no calla contrarios más que el rival. **Empata** si no
llega a esa diferencia pero tampoco queda por debajo. **Pierde** en cualquier otro caso. Contra los servicios que corrés
una sola vez se informa la diferencia, sin afirmar que no sea azar.

El resultado se publica como salga, con lo que haya costado en tokens y en minutos.

## 9. Qué puede salir mal

| Riesgo | Señal temprana | Qué se hace |
|---|---|---|
| Leer todo cuesta demasiado para un plan común | Más de 20.000 tokens por artículo después de abaratar | Filtro más estricto o fichas fijas leídas una sola vez |
| Las tablas del PDF salen desordenadas y el dato se lee mal | Errores concentrados en celdas numéricas | Mirar esa página como imagen, solo en esas celdas |
| Un «no lo informa» falso, dicho con seguridad | Más de 5 % en desarrollo | Segunda lectura obligatoria en ese estado |
| La clave favorece a la matriz | Muchos hallazgos ajenos agregados después de las corridas | Se informa cuántos y se recalcula con y sin ellos |
| Elicit o NotebookLM ya lo hacen igual de bien | La comparación de la fase 6, o antes si querés adelantarla | Se dice, y se revisa si EZ tiene sentido |
| Un filtro de seguridad del modelo corta la revisión de artículos | Pasó dos veces el 26 de diciembre | Se registra como hueco visible, no se reformula para esquivarlo, y se decide con vos si la apuesta sigue |
| El agente no puede lanzar subagentes | Pasó en la prueba anterior | EZ entrega los lotes para leerlos de a uno, más lento |

El quinto es el más serio para el proyecto. Recomiendo adelantarlo: cargar los 45 de desarrollo en NotebookLM y pedirle
la tabla lleva poco, y si sale bien cambia todo lo que sigue.

## 10. Lo que no haría

1. **Búsqueda semántica con vectores.** Mejora la búsqueda, pero sigue siendo un tope de pasajes. Se reconsidera solo si el
   filtro de carpetas grandes no llega al 95 %.
2. **Otro ajuste de `corpus_fit`.** Los umbrales ya se probaron y no alcanzan.
3. **Un segundo agente que converse.** Cuesta contexto y no agrega lectura.
4. **Borrar el camino de NotebookLM ahora.** No estorba si no está en el recorrido por defecto.
5. **OCR de escaneados.** Importa, pero no explica por qué EZ pierde hoy.

## 11. Lo que tenés que decidir

1. **El orden.** Si el experimento va antes que el código, como propongo.
2. **Los criterios.** Los márgenes de $0{,}10$ y $0{,}15$ son propuestas mías. Una vez fijados no se mueven.
3. **El gasto.** Si autorizás la primera vuelta del experimento, unos 4,7 millones de tokens de tu plan.
4. **Tu bibliografía.** Si aportás hasta 45 PDFs y ocho preguntas, y si se corren en tu máquina o los subís acá.
5. **Los rivales manuales.** Si corrés ChatGPT y NotebookLM, y si sumamos Elicit.
6. **La disciplina de la prueba A.** Conviene una que conozcas, para poder revisar la clave.

Las tres primeras quedaron aceptadas el 26 de diciembre. Faltan la cuarta, la quinta y la sexta.
