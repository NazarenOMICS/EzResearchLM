# ¿Sirve EZ para preguntarle a una bibliografía propia? Diagnóstico

2026-12-27. 47 artículos abiertos sobre nanofluidos, 8 preguntas, 90 datos en la clave. Preguntas y clave se commitearon antes de
correr nada (`preguntas.md`, `clave.md`). Se corrigió a ciegas. Los puntajes por pregunta están en `resultados.json`.

## La respuesta corta

**Hoy EZ no se justifica para este uso.** El mismo agente (Claude Sonnet 5.6) encuentra lo mismo sin EZ, en menos tiempo y con menos
gasto. Y no es que EZ busque bien y el agente también: en las preguntas que recorren toda la bibliografía el agente **deja de lado la
búsqueda de EZ** y recorre los PDFs con scripts propios. Tiene razón en hacerlo, porque esa búsqueda muestra un tercio de los
artículos que tienen el dato.

Una parte parece mejorar el resultado: **que otro lector relea cada afirmación junto a su frase** (`ez check`). Recomiendo achicar EZ a eso, más
una búsqueda que rinda cuentas de todos los artículos, y probarlo con una bibliografía más grande antes de construir otra cosa.
La matriz por lectura completa no la construiría ahora.

## Resultados medidos

| | EZ + Sonnet | Sonnet solo | Sonnet + método | NotebookLM |
|---|---|---|---|---|
| Datos entregados, de 90 | **87** | **88** | **90** | 58 |
| … de ellos, con reservas | 7 | 7 | 5 | 3 |
| Omitidos sin avisar | 3 | 2 | 0 | 30 |
| Ausencias falsas | 0 | 0 | 0 | 2 |
| Atribuidos a un artículo que no lo dice | 0 | 0 | 0 | 5 |
| La pregunta sin respuesta (P8) | bien | bien | bien | bien |
| Afirmaciones que su frase sostiene del todo | **91 %** (74/81) | 81 % (68/84) | 78 % (68/87) | no medido |
| … que su frase no sostiene | 0 | 3 | 4 | no medido |
| Da la página del PDF | sí | sí | sí | no |
| Minutos, las 8 preguntas | 18 | 11 | 36 | 10 |
| Costo equivalente en API (USD) | 3,8 | 3,2 | 15,8 | — |

«Con reservas» es que da el dato y aclara un límite real, por ejemplo que el artículo dice «hilo caliente» y no «transitorio».
«Método» es un texto de una página (`metodo-sistema-3.md`): leer todo con subagentes, armar fichas y tablas, comprobar frases.

**Repetición de lo parejo** (P5 y P6, las dos de contradicción, conversación nueva): EZ 24 de 25, Sonnet solo 24 de 25. Empate confirmado.

**Lo que ayuda es la segunda lectura, no la comprobación literal.** En P5 y P6, sumando las repeticiones, la frase sostiene del todo la afirmación en:

| | Afirmaciones bien sostenidas |
|---|---|
| EZ, cuando el agente corrió `ez check` | 31 de 37 (84 %) |
| EZ, cuando lo salteó | 14 de 26 (54 %) |
| Sonnet solo | 19 de 40 (48 %) |

EZ deja saltearla, y en la repetición el agente la salteó en las dos preguntas.

**Volver otro día** (las mismas dos preguntas con otras palabras, conversación nueva): EZ encontró la respuesta guardada y pidió
entregarla. El agente la ignoró las dos veces y rehízo todo: 320 y 245 segundos, contra 158 y 97 la primera vez.

## En qué paso se perdió cada dato de EZ

| Paso | Datos perdidos, de 90 |
|---|---|
| PDF mal leído | 0 |
| Descartado como si fuera referencias | 0 |
| `ez find` lo trajo y el agente tiró esa salida sin leerla | 2 |
| Lo recibió y no lo abrió | 1 |
| Lo leyó y no lo usó / `ez answer` lo rechazó / se perdió al redactar | 0 |

Ausencias falsas y afirmaciones que dicen otra cosa que su frase: 0 en esta corrida (en la repetición sin segunda lectura hubo 1). Las 7 «parciales» son frases a las que les falta un pedazo de
lo afirmado.

El número chico engaña: **no se perdió más porque el agente no usó EZ para buscar**. En las seis preguntas que recorren todo hizo un
solo `ez find` por pregunta; en cinco cortó la salida a los primeros 300 a 1.500 caracteres. Repetí esas mismas búsquedas leyendo la salida
entera: muestran un pasaje de 31 de los 90 datos, la página correcta de 21, y nombran al artículo en 58. Si hubiera confiado en EZ, se
habría salteado la mayoría sin saberlo. En la pregunta puntual (P7) EZ sí alcanzó, en 26 segundos.

## Causas, de la más cara a la más barata

**1. La búsqueda muestra 10 pasajes y no dice que hay más.** (`CANDIDATES` y `PER_FORMULATION` en `answers.py`.)
Costo: hasta 59 de 90 datos sin pasaje para quien confíe en ella; en la práctica, los scripts que el agente escribe cada vez.
Con tres formulaciones mías y la primera versión de la clave (97 datos), el tope actual muestra 31; con 30 pasajes, 65; con 60, 86. Tarda lo mismo.
*Arreglo:* una fila por artículo, todos, con sus mejores pasajes y la lista de los que no tuvieron ninguna coincidencia.
*Mejora esperada (supuesto):* que el agente deje de escribir scripts y el tiempo se acerque al de Sonnet solo.

**2. El aviso de artículos sin usar mira la lista equivocada.** `not_cited` revisa los 15 «cercanos al tema» y no los pasajes encontrados.
Costo: 2 de los 3 omitidos estaban en esos pasajes y nadie avisó. Además, con 8 artículos sin revisar, `next_action` dice «Entrega la respuesta».
*Arreglo:* que cada artículo con coincidencias quede citado o descartado con motivo antes de entregar. *Mejora esperada (supuesto):* de 87 a 89 o 90.

**3. Siete de 47 artículos quedan nombrados como su archivo.** Costo: el tercer omitido. EZ le avisó al agente que no había usado
«1.4001304», sin título. Se llama «The Classical Nature of Thermal Conduction in Nanofluids», que es la respuesta.
*Arreglo:* mostrar el título impreso en la primera página, marcado como no confirmado.

**4. Acepta un «no está» falso.** Costo en esta prueba: 0, pero lo reproduje. Con 19 artículos que usan hilo caliente, `ez answer --not-found` lo
registró tras una búsqueda, sin leer nada, y ordenó: «Dile a la persona, sin rodeos, que no lo encontraste». Para quien escribe una tesis es
el peor error posible. *Arreglo:* el mismo de la causa 2; sin rendir cuentas de los artículos con coincidencias no hay «no está».

**5. Acepta lo contrario de lo que dice la frase.** Costo aquí: 0, reproducido: registró «No usaron el método del hilo caliente» con la frase
«A transient short hot-wire method was used» y respondió «Entrega la respuesta». Un programa no puede juzgar eso; la segunda lectura sí.
*Arreglo:* que `ez answer` no diga «entrega» hasta que `ez check` tenga veredicto, y que la página diga quién leyó. *Mejora esperada (supuesto):*
la del cuadro de arriba, en todas las respuestas y no solo cuando el agente se acuerda.

**6. Lo guardado no se aprovecha.** Costo: ningún dato, pero volver otro día salió más caro que preguntar por primera vez. No sé por qué el agente
desconfía; puede ser que la respuesta guardada no diga qué artículos revisó. Con la causa 2 resuelta sí lo diría (supuesto).

**7. Un «no está» honesto queda mal rotulado.** `--not-found` no admite frases, así que P8 («no hay ninguno, lo más cercano es…») quedó
guardada como «Respondida en parte».

### Sospechas que pesaron poco

- **Descartar el texto después de las referencias:** en 3 de 47 artículos se pierde contenido real, pero ninguno de los 90 datos.
- **Rechazos equivocados de `ez answer`:** acepta las 384 frases copiadas de su propio texto. En 12 preguntas hubo 8
  rechazos: 3 por una frase que no coincidía letra por letra, 2 por un número que no estaba en la frase, 2 por frases de menos de seis palabras y 1
  por una afirmación sin referencia. Informa un error por vez; costó vueltas, ningún dato.
- **`ez recall`:** el veredicto contradictorio existe, pero ningún agente lo usó en las 12 preguntas.

## Qué sacaría del camino de los PDFs propios

- `about_it` y `abstract_ends`: el 56 % de la respuesta de `ez find` que medí. Los reemplaza la fila por artículo.
- `ez recall` y el mapa de temas: no intervinieron en ninguna respuesta.
- El recordatorio de NotebookLM en cada JSON, y las instrucciones que no son de este uso. El agente leyó unos 25 KB; debería alcanzar una página.

No borraría reglas del resto de EZ (investigaciones con NotebookLM): esta auditoría no lo midió.

## Recomendación

**Achicar, y construir una sola cosa nueva: que EZ rinda cuentas de todos los artículos.** En este orden, cada paso con su test y vuelta a medir:

1. `ez find` con una fila por artículo, y títulos legibles (causas 1 y 3).
2. `ez answer` pide citar o descartar con motivo cada artículo con coincidencias, informa todos los errores juntos y no acepta «no está» sin eso
   (causas 2, 4 y 7).
3. La segunda lectura pasa a ser parte de entregar (causa 5).
4. Guía de una página para este uso, y sacar lo de la lista anterior.

**Por qué no la matriz por lectura completa.** Leer todo fue lo único que no omitió nada, pero ganó 2 datos de 90 contra el agente solo y costó
cinco veces más. Las fichas guardadas tampoco abarataron lo siguiente: P2, P3 y P4 costaron más que sin fichas, y en P6 y P8 hubo que releer
los 47. Cada lectura completa costó de 3 a 5 USD equivalentes, entre 17 y 27 % de la ventana de 5 horas del plan Pro. La dejaría como opción para una
pregunta decisiva, avisando el costo antes.

**Lo que esto no promete.** Aun saliendo bien, EZ empataría en datos encontrados y ganaría en frases que sostienen lo dicho. Eso puede no ser
«claramente mejor». Si después de estos pasos no supera a Sonnet solo con otros artículos, dejaría solo la guía y el comprobador de citas.

### Qué haría equivocada esta recomendación

- **Con más artículos la cuenta puede darse vuelta.** Con 47, las coincidencias que el agente leía ya ocupaban entre 35 y 110 KB por pregunta. Con 200 o 300 el agente solo
  no podría leerlas, y ahí EZ tendría lugar para ganar, o la matriz para justificarse. **Es lo primero que mediría**, y sale barato: estos 47, que ya
  tienen clave, mezclados con unos 150 más del mismo tema.
- Que en otro tema los datos no se dejen encontrar por palabras. Aquí sí se dejaron, aun en las preguntas pensadas para que no.
- Que el agente tampoco confíe en la búsqueda nueva. Se ve en los registros desde el primer paso, y sería motivo para frenar.

## Medido y supuesto

**Medido:** todas las tablas, las causas 1 a 5 y 7, y los costos. **Supuesto:** toda mejora esperada, por qué se ignora lo guardado y lo que pasaría con
más artículos.

**Límites.**
- Una corrida por sistema; solo P5 y P6 se repitieron. Una diferencia de 1 o 2 datos es ruido: entre 87, 88 y 90 no hay ganador firme.
- La fidelidad la juzgó un solo lector económico, a ciegas. Sumando las repeticiones, EZ queda en 83 % y Sonnet solo en 73 %: en el borde del azar
  (p = 0,055). La diferencia entre correr `ez check` y saltearlo es más clara (p = 0,01), pero la busqué después de ver los datos. Es lo que más
  conviene repetir.
- La clave la leyeron modelos de Claude, igual que tres de los cuatro sistemas. Se ajustó una vez, para todos por igual, después de comparar respuestas.
- **Error mío:** en la primera corrida el entorno de EZ tenía un lector de PDF que yo había instalado para otra medición, y el agente lo usó en sus
  scripts. En la repetición lo saqué y se comportó igual, con otro lector.
- El agente de EZ, el de Sonnet solo y el del método respondieron las ocho en una misma conversación; NotebookLM, una nueva por pregunta.
- **ChatGPT no se probó.** No hay ningún dato sobre si EZ le gana. La prueba está lista para pegar en `para-chatgpt.md`.
