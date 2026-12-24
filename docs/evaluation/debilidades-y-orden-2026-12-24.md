# Debilidades del objetivo, y qué conviene hacer hoy

Fecha: 2026-12-24. Complementa [plan-base-local-2026-12-24.md](plan-base-local-2026-12-24.md).

## 1. La debilidad de fondo: una base más grande empeora el problema que no está resuelto

El objetivo dice «queda todo clasificado y al preguntar simplemente se recupera». Eso da por hecho que
recuperar funciona, y está medido que no del todo: el acierto de la recuperación se estancó en 0,76 sobre
37 preguntas del corpus real, y los cuatro errores graves son «preguntas vecinas», parecidas al tema y sin
respuesta en los artículos. Ya está descartado con datos que umbrales, métrica de foco o afirmaciones de
hueco lo muevan, porque la recuperación léxica no puede distinguirlas.

Lo importante es la dirección del efecto. Cuantas más afirmaciones tenga la base, más vecinas hay que
parecen responder y no responden. Es decir que llenar la base antes de arreglar la recuperación no mejora
el producto: multiplica el modo de fallar que más daño hace, que es contestar con algo que suena pertinente
y no sostiene la afirmación. Por eso la medición tiene que ir antes que la generación.

## 2. El objetivo aumenta la dependencia de Google, justo cuando el trabajo la estaba bajando

Tu propia estrategia de hace dos semanas era que la web no se descarta por los tokens sino porque la
sesión de Google del usuario no puede vivir en un servidor. Todo el trabajo de diciembre fue en esa
dirección, y `ez pdf` es el primer camino de evidencia que no pasa por esa sesión. Poner a NotebookLM a
generar el conocimiento tira para el otro lado: lo vuelve el órgano central.

No digo que esté mal, digo que necesita dos condiciones explícitas. Primera, que todo lo que NotebookLM
genere se vuelva a comprobar en local contra el PDF, porque si no una respuesta equivocada queda guardada y
se repite para siempre, con la autoridad de estar en la base. Segunda, que la base ya generada funcione
entera sin esa sesión: si mañana NotebookLM cambia o se cae, lo que ya está extraído tiene que seguir
respondiendo. Con esas dos condiciones, usar NotebookLM como generador es la decisión correcta; sin ellas,
es cambiar un problema por otro peor.

## 3. El costo de consultar crece con el tamaño de la base

Hoy cada `ez recall` vuelve a validar todas las afirmaciones del proyecto y a leer el texto de los 30 PDF:
177 afirmaciones y 1.111 páginas, en unos 4 segundos. Ese trabajo es lineal en el tamaño de la base. Si la
extracción sistemática multiplica las afirmaciones por diez, la consulta deja de ser de segundos, y
justamente la promesa del objetivo era lo contrario. Así que el índice incremental no es una mejora
opcional de velocidad: es el requisito para que la base pueda crecer.

## 4. Falta una meta de exactitud, y es la que decide si esto sirve

Las metas que escribí son de costo, velocidad y acierto de recuperación. Ninguna dice si la respuesta
entregada estaba sostenida por su pasaje. Es lo único que a un tesista le importa de verdad, y es
medible: sobre el banco de preguntas, qué proporción de respuestas nombra un marcador cuyo pasaje contiene
literalmente lo que la respuesta afirma. Esa métrica tiene que estar junto a las otras tres, y ser la que
manda cuando choquen.

## 5. Todo se midió con un corpus, una disciplina y un usuario

Etambutol en *C. glutamicum*, 30 fuentes, y vos como único validador. Hay supuestos horneados ahí que no
vamos a ver hasta que entre otro corpus: el tokenizador trata el español y el inglés de cierta manera, la
nomenclatura química genera palabras que la recuperación parte raro, y los artículos de esa área tienen
una forma que no es la de, digamos, ciencias sociales. Probar con un corpus chico de otra disciplina es la
forma más barata de encontrar eso, y conviene hacerlo antes de LinkedIn, no después.

## 6. Nadie está midiendo si la respuesta sirve

Todas nuestras métricas son mecánicas: llamadas, segundos, disciplina de marcadores, acierto de
recuperación. Ninguna dice si la respuesta era la que la persona necesitaba. Antes de publicar, una sola
pregunta real de tu tesis respondida de punta a punta y juzgada por vos vale más que cualquiera de esas
métricas, porque es la única que mide lo que el producto promete.

## 7. El orden que recomiendo

Primero medir, después construir. En concreto:

1. **Re-etiquetar el banco de 51 preguntas contra las 30 fuentes.** Hoy da 0,59 porque quedó viejo, no
   porque el código empeoró. Sin un banco válido, cualquier cambio en la búsqueda es a ciegas.
2. **Atacar la recuperación y medirla contra ese banco**, con la meta de superar 0,76 o dejar constancia
   de que no se puede y quedarnos con el remedio por procedimiento.
3. **Índice incremental de la base**, que es lo que permite que crezca sin que la consulta se vuelva lenta.
4. **Piloto de extracción con NotebookLM sobre unos cinco artículos**, midiendo tiempo de reloj, si hay
   límites de uso, y cuántas de las afirmaciones extraídas resisten la comprobación del pasaje literal
   contra el PDF. Solo entra a la base como conocimiento confiable lo que pasa esa comprobación; el resto
   queda marcado como sin verificar y no se puede citar.
5. **Recién entonces la extracción completa**, si el piloto da bien.

Dos cosas que agrego al diseño, no al orden. Las preguntas fijas de la extracción no cubren lo particular
de cada tesis, así que toda respuesta nueva y verificada tiene que sumarse a la base y `ez pdf` quedar como
respaldo para lo que las preguntas fijas no tocaron. Y el curado tiene que ser visible: hoy `ez knowledge`
ya muestra qué fuentes están cargadas sin conocimiento extraído, qué se repite y qué conviene cotejar, y
esa es la pantalla desde la cual decidir qué extraer.

## 8. Qué es lo mejor hoy para el futuro del programa

Si tuviera que elegir una sola cosa: que la base local sea el camino por defecto y que se pueda confiar en
lo que devuelve. No una función más. Eso es lo que resuelve los cuatro problemas que vos mismo listaste al
mismo tiempo, porque una consulta local es barata en tokens, es rápida, no depende de la sesión de Google y
no necesita que NotebookLM esté fino. Todo lo demás del plan es instrumental a eso.
