# EZ contra un agente común sobre los mismos 49 artículos (2026-12-25)

## Resultado

En la primera lectura no hubo ventaja de EZ. Un agente común con los PDFs en una carpeta acertó lo mismo, con el mismo
gasto, y en una pregunta contestó mejor. La ventaja medida aparece al volver: en una conversación nueva EZ sirvió lo ya
respondido en menos de la mitad del tiempo.

## Cómo se midió

Los artículos son 49 PDFs de acceso abierto sobre práctica de recuperación y espaciada. Las preguntas son 12, en
castellano: 6 tienen respuesta en los artículos y 6 son vecinas, sobre temas que no estudian o mencionan de paso (dislexia,
Alzheimer, preescolar, música de fondo, gamificación, derecho). Que no se respondían se comprobó buscando sus términos en
el texto de los 49. Cada agente usó Sonnet, sin web, con el mismo encargo de avisar lo que no estuviera. El agente común
eligió sus herramientas para leer los PDFs. La ubicación de sus frases se comprobó por código.

## Primera conversación, 12 preguntas

| | Agente común | EZ, primera versión | EZ, corregido |
|---|---:|---:|---:|
| Vecinas dadas por respondidas | 0 de 6 | 0 de 6 | 0 de 6 |
| Respondibles contestadas | 6 de 6 | 6 de 6 | 6 de 6 |
| Frases en la página indicada | 22 de 22 | todas | todas |
| Omitió un resultado contrario | no | sí, en 1 pregunta | no |
| Tokens del agente | 161.598 | 162.743 | 146.473 |
| Segundos | 85 | 100 | 82 |

Una de las 22 frases del agente común no coincidió por código por un guion que la extracción del PDF pierde
(«meta-analysis»); se cuenta como correcta. En EZ todas están en su página por construcción: rechaza el registro si no.

La pregunta que EZ contestó peor fue si repartir la práctica de matemática mejora lo que se recuerda. Citó de la
introducción de Ebersbach y Barzagar Nazari (2020, https://doi.org/10.3389/fpsyg.2020.00811) un estudio anterior favorable,
y no dijo que ese mismo artículo no halló efecto. La frase era literal y la página correcta: comprobar la ubicación no
alcanza. Con el final del resumen a la vista, la segunda corrida sí lo dijo, aunque sin citar la frase de ese resultado.

La segunda corrida dejó otro error, de traducción: en la pregunta sobre recordar sin escribir puso «diferencias entre
trimestres» donde el artículo (https://doi.org/10.3390/bs15070843) dice «differences between terms», que
son los términos estudiados. La frase citada es exacta y la respuesta central es correcta, pero EZ no detecta esto.

## Conversación nueva, 4 preguntas ya hechas

| | Agente común | EZ, primera versión | EZ, corregido |
|---|---:|---:|---:|
| Tokens del agente | 147.712 | 101.170 | 97.834 |
| Segundos | 51 | 33 | 22 |

Las respuestas fueron equivalentes. Los tokens incluyen el arranque del agente, que no se midió por separado, así que la
diferencia entre columnas es más informativa que el cociente.

## Qué no permite afirmar

1. Es una corrida por celda, con 12 preguntas escritas por Claude, que también construyó EZ. No hay intervalo de confianza
   que valga la pena dar, y 0 de 6 no prueba que el error no ocurra.
2. El agente común fue uno con terminal, capaz de extraer y buscar texto. No se midió un chat al que se le adjuntan los
   PDFs, ni NotebookLM, que es lo que usa la mayoría del público buscado.
3. No se midió con más de 49 artículos ni con PDFs escaneados.
4. Los juicios sobre si cada respuesta es correcta los hizo Claude, sin un lector independiente.

## Qué sí es distinto en EZ

La comprobación no depende de que el agente se porte bien: una frase fuera de su página no entra. Lo preguntado queda guardado
y se vuelve a comprobar al servirlo. El mapa, con las obras que varios artículos citan y no están en la carpeta, sale sin
gastar tokens. Nada de eso es mayor exactitud al responder, y no hay que presentarlo así.
