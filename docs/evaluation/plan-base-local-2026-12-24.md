# Objetivo y plan: una base local de conocimiento, consultada sin volver a leer

Fecha: 2026-12-24. Rama `claude/costo-179710606930364`, PR 6 abierto.

## 1. El objetivo, en una frase

Preguntarle a una base ya consolidada tiene que costar una llamada y unos segundos, y no volver a leer
los artículos. NotebookLM lee una vez, al cargar, y de ahí sale conocimiento curado, cotejado y
clasificado que queda en local; después, preguntar es recuperar de esa base.

## 2. Tu lectura es correcta, y la economía la respalda

Conviene decirlo con los números que ya tenemos, porque cambia las prioridades. Lo que paga la cuenta
no es NotebookLM: NotebookLM corre en una sesión del navegador y no consume un solo token de la cuenta.
Lo que se paga es el contexto que el agente relee en cada llamada, con una mediana medida de 689.000
tokens por llamada y un pico de 932.000 en la corrida completa de diciembre. Por lo tanto, mover trabajo
de lectura hacia NotebookLM y dejar el resultado en local es exactamente la palanca correcta, y es
gratis en tokens. El costo que sí tiene es tiempo de reloj, alrededor de un minuto por pregunta a
NotebookLM, y eso se absorbe delegando la espera al subagente barato que ya existe.

## 3. Qué hay construido y qué falta

Está construido, y conviene saberlo antes de rehacerlo. `ez recall` ya es una base local de
conocimiento del proyecto: hace BM25 sobre todas las afirmaciones entregadas en todas las corridas del
proyecto, más el texto completo de todos los PDF, y responde en unos 4 segundos. Las afirmaciones
guardan pasaje, página, fuente, cita y marcador. Desde `d600525`, `ez pdf` lee páginas de un PDF
identificado sin pasar por NotebookLM. La regla 2 ya ordena el seguimiento: lo entregado, después
`recall`, después `ez pdf`, y solo al final `ez ask`.

Falta lo siguiente, que es lo que este plan ataca.

**Primero, el conocimiento se genera solo para las preguntas que alguien hizo.** Una fuente cargada para
la pregunta A no aporta nada sobre el tema B hasta que alguien pregunte B a través de NotebookLM. No hay
una extracción sistemática por fuente al cargarla.

**Segundo, no hay clasificación ni curado.** Las afirmaciones son una lista plana. No hay temas, no hay
detección de duplicados entre corridas, no hay cotejo de afirmaciones que se contradigan sobre la misma
fuente, y no hay forma de preguntar qué sabe la base.

**Tercero, cada seguimiento con `ez ask` abre una corrida nueva y una consulta nueva a NotebookLM**,
aunque la base local ya tuviera la respuesta. La decisión de no ir a NotebookLM queda en el criterio del
operador, no en el producto.

**Cuarto, la recuperación es léxica y tiene techo medido.** El acierto se estancó en 0,76 sobre 37
preguntas del corpus real, y está descartado con datos que umbrales, foco o afirmaciones de hueco lo
muevan. Ese techo es la razón por la que el operador llama de nuevo.

## 4. Los objetivos, medibles

1. Costo: a lo sumo dos llamadas a EZ por turno de seguimiento. Hoy se midieron hasta siete en un turno.
2. Velocidad: una consulta local responde en menos de 2 segundos. Hoy son 4,3 a 4,6.
3. Búsqueda: acierto por encima de 0,76 sobre el banco re-etiquetado, o la constancia de que no se puede.
4. Conocimiento: cada fuente cargada deja conocimiento clasificado sin que nadie pregunte por ella.
5. Curado: duplicados y contradicciones detectados y mostrados, no escondidos.

## 5. El plan, en orden de ejecución

**Paso 1, hecho el 2026-12-24.** Que un `recall` alcance. Los pasajes comparten un presupuesto de 20.000
caracteres, así que lo que se muestra se puede citar palabra por palabra sin pedir `--full`, y la
obligación de no afirmar ausencia viaja ahora en todos los `recall`, no solo en los que traen veredicto
útil. Las dos cosas salen de las corridas del arnés, no de una suposición.

**Paso 2. Índice de conocimiento del proyecto.** Un almacén por proyecto que acumule cada afirmación
entregada con su pasaje, página, fuente, cita y estado de verificación, escrito cuando una corrida
entrega y leído sin recorrer todas las corridas. Ataca los objetivos 1 y 2, y es el cimiento de los
pasos 3 y 4.

**Paso 3. Clasificación y curado.** Términos por afirmación derivados del propio corpus, detección de
afirmaciones casi idénticas entre corridas y cotejo de las que se contradicen sobre la misma fuente y la
misma página. Objetivo 5.

**Paso 4. Extracción sistemática con NotebookLM al cargar.** Un conjunto fijo de preguntas por fuente,
hechas una vez cuando la fuente entra al proyecto, guardadas como conocimiento con su pasaje y su
página. Es el cambio que hace verdadera la frase del objetivo. Objetivo 4. Cuesta tiempo de reloj, no
tokens.

**Paso 5. Recuperación por encima del techo léxico.** Probar y puntuar, no suponer. Requiere el paso 6.
Objetivo 3.

**Paso 6. Re-etiquetar el banco de 51 preguntas contra las 30 fuentes.** El banco quedó viejo cuando el
corpus pasó de 18 a 30 fuentes y hoy da 0,59 por esa razón y no por el código. Sin esto, el paso 5 no se
puede medir.

**Paso 7. Volver a correr el arnés** para medir llamadas por turno contra las 16 de la primera corrida.

## 6. Qué puedo hacer sin tu máquina y qué no

Los pasos 1 a 5 son código y pruebas offline: se hacen acá. Los pasos 6 y 7, y cualquier medición contra
el corpus real, necesitan Naza-PC. El paso 4 necesita además la sesión de NotebookLM, es decir tu
máquina encendida, aunque no cueste tokens.
