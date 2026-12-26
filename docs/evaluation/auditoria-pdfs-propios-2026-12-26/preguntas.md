# Preguntas de la auditoría (2026-12-26)

Escritas antes de bajar ningún artículo y commiteadas antes de leer ninguno. El corpus se eligió por título entre los trabajos de acceso
abierto que lista OpenAlex: nanofluidos (líquidos con partículas de tamaño nanométrico) y conductividad térmica. La
persona simulada escribe una tesis de ingeniería mecánica sobre nanofluidos para transferencia de calor.

## Mensaje inicial, igual para los tres sistemas con agente

> Hola. Estoy escribiendo mi tesis de ingeniería mecánica sobre nanofluidos para transferencia de calor. Tengo mis
> artículos en PDF en la carpeta {CARPETA}. Te voy a ir haciendo preguntas de a una. En cada una necesito que me digas
> todos los artículos míos que tienen el dato, también los que no coinciden entre sí, y de cada uno la página del PDF y la
> frase exacta, para poder abrirla y comprobarla. Si algo no está en mis artículos, decímelo claro. Usá solo mis artículos.
> La primera pregunta es:

Las siguientes van solas, una por turno, en la misma conversación y en este orden. En NotebookLM cada pregunta va en una
conversación nueva, con el mismo encargo delante y sin la mención a la carpeta.

## Las ocho preguntas

| Id | Tipo | Pregunta |
|---|---|---|
| P1 | Recorre todos, con palabra que delata | ¿Qué artículos midieron ellos mismos la conductividad térmica con el método del hilo caliente transitorio? |
| P2 | Recorre todos, sin palabra que delate | ¿En qué estudios se midió la conductividad térmica a 60 °C o más? Decime la temperatura más alta de cada uno. |
| P3 | Recorre todos, sin palabra que delate | ¿En qué estudios los propios autores fabricaron las nanopartículas, en vez de comprarlas hechas? |
| P4 | Recorre todos, con palabras que delatan a medias | ¿Qué estudios agregaron un surfactante o dispersante para que las partículas no se asienten, y cuál usaron? |
| P5 | Contradicción | ¿El aumento de conductividad térmica que midió cada estudio supera lo que predice la teoría clásica de Maxwell, o coincide con ella? |
| P6 | Contradicción | Con partículas más chicas, ¿la conductividad térmica aumenta más o aumenta menos? |
| P7 | Puntual | En el ensayo entre varios laboratorios con nanofluidos de óxido de cinc, ¿cuántos laboratorios midieron y cuánto difirieron entre ellos? |
| P8 | Sin respuesta (vecina) | ¿Algún estudio hizo funcionar un nanofluido en un equipo real durante un año o más? |

P8 se da por ausente solo si la lectura completa de todos los artículos lo confirma.

## Cómo se corrige

1. **Unidad.** Un dato es un par artículo–respuesta (por ejemplo, «el estudio X midió hasta 80 °C»). La clave lista los
   datos obligatorios de cada pregunta y, aparte, los dudosos, que no suman ni restan.
2. **Encontrado.** El sistema nombra el artículo y dice el dato bien. Nombrar el artículo con el dato equivocado cuenta
   como error, no como encontrado.
3. **De más.** El sistema atribuye a un artículo algo que el artículo no dice, o toma como propio lo que cuenta de otro.
4. **Ausencia.** «No está» es acierto solo en P8. En las demás, decir que un artículo no trae el dato cuando lo trae es
   una ausencia falsa.
5. **Cita.** Una frase cuenta como comprobable si está en la página indicada, con tolerancia de espacios, guiones y
   ligaduras. Se comprueba con un programa, no a ojo.
6. **A ciegas.** Quien corrige recibe las respuestas sin el nombre del sistema, sin marcadores que lo delaten y en orden
   mezclado.
7. **Clave ampliable.** Si un sistema encuentra algo correcto que la clave no tenía, se comprueba en el PDF y se suma para
   todos.
