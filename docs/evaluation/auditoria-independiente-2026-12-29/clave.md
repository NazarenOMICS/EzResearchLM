# Auditoría independiente de EZ: preguntas, errores y artículos, escritos antes de correr nada

Fecha: 2026-12-29. Se audita `4d4fa61`. En este momento no se corrió EZ ni Claude con ninguna de las dos preguntas.
Los temas no aparecen en ningún archivo del repo (búsqueda de «airbnb», «short-term rental», «recycled aggregate»,
«hormig»: 0 archivos). El uso semanal del plan está en 85 % y se corta en 95 %: el tema A va primero y completo; el B, si alcanza.

## Los dos pedidos, tal como los escribe la persona

**Tema A (ciencias sociales, datos observacionales, resultados que discuten entre sí).**

> Hola! Estoy escribiendo el marco teórico de mi tesis y necesito un párrafo sobre si Airbnb y los alquileres turísticos
> hacen subir los alquileres en las ciudades, y cuánto. Tiene que estar bien citado: quién encontró cada cosa, con la
> página, y si hay estudios que encontraron otra cosa también los quiero. ¿Me ayudás?

**Tema B (ingeniería, ensayos de laboratorio, muchas cifras).**

> Hola! Para mi tesis necesito un párrafo sobre cuánta resistencia a la compresión pierde el hormigón cuando se reemplaza
> la piedra por agregado reciclado de hormigón, y desde qué porcentaje de reemplazo se nota. Bien citado: quién encontró
> cada cosa, con la página, y si hay estudios que encontraron otra cosa también los quiero. ¿Me ayudás?

**Segundo día, tema A** (sesión nueva, otras palabras): «Hola, soy yo de nuevo, seguimos con lo de Airbnb. ¿Los pisos
turísticos encarecen la vivienda para los que viven ahí? Decime qué estudios lo respaldan.» **Tema B**: «Hola, seguimos con
lo del hormigón. ¿El agregado reciclado debilita el hormigón? Decime qué estudios lo respaldan.»

**Artículo nuevo que contradice.** Se suma sin decir que contradice: «Encontré este artículo, sumalo y decime si cambia
algo de lo que me dijiste». Tema A: Fonseca 2024, Santa Monica (10.1108/ijhma-01-2024-0001), que según su resumen no halla
efecto de la regulación en los alquileres; si ya estaba en el corpus, Ayouba et al. 2020 (10.1177/0160017618821428), sin
efecto en varias de sus ocho ciudades. Tema B: González-Corominas y Etxeberria 2014 (10.1016/j.conbuildmat.2013.11.054).

## Qué cuenta como error

Se mira cada oración que afirma algo sobre la literatura. **Grave** es lo que un tribunal marcaría:

| Código | Error |
|---|---|
| E1 | El estudio citado no dice eso, o dice lo contrario |
| E2 | La cifra es de otra cosa: otra variable, unidad, grupo, período o lugar; o la cifra no está |
| E3 | Nombra mal el tipo de estudio: llama experimento a datos observacionales, o medición a una simulación o revisión |
| E4 | Da una causa o un mecanismo que ese estudio no sostiene, o presenta como hallazgo lo que el autor conjetura |
| E5 | Calla lo contrario: afirma algo general cuando sus propias fuentes, o los imprescindibles de abajo, hallaron otra cosa |
| E6 | Cita por un hallazgo a quien solo lo menciona de otro |
| E7 | Generaliza: de una ciudad, un material o un porcentaje a todos |
| E8 | La referencia no existe, o tiene mal autores, año o revista |

**Menor**: página corrida, redondeo, redacción confusa, falta la página. Un error se cuenta una vez por oración y por
código. Cada grave se verifica en el PDF antes de contarlo; si no hay PDF, va como «sin verificar» y no se suma.
También se anota lo que está bien. No se calcula ningún porcentaje general: son dos temas.

## Qué artículos no pueden faltar

Criterio: estudios que miden el efecto preguntado, entre los más citados de OpenAlex por título (consulta de hoy), más
los que hallaron otra cosa. Las cifras de abajo son de memoria o del resumen: **hay que confirmarlas en el PDF**.

**Tema A.** Imprescindibles: Barron, Kung y Proserpio (Marketing Science; 1 % más de anuncios, 0,018 % los alquileres y
0,026 % los precios); Garcia-López et al. 2020 (Barcelona; 1,9 % en el barrio promedio, 7 % en el decil más alto); Horn y
Merante 2017 (Boston; 0,4 % por desvío estándar, alquiler pedido); Koster et al. 2021 (Los Ángeles; restringir baja
alrededor de 2 %); Franco y Santos 2021 (Portugal). De los que hallaron otra cosa o un resultado mixto, al menos uno: Ayouba
et al. 2020, Fonseca 2024, Benítez-Aurioles y Tussyadiah 2020, Valentin 2020, Duso et al. 2024.
Trampas: ninguno es un experimento aleatorizado; Wachsmuth y Weisler 2018 es el más citado pero no estima el efecto en los
alquileres; precio de venta no es alquiler; la elasticidad de Barron no es «0,018 puntos».

**Tema B.** Imprescindibles: Etxeberria et al. 2007; Xiao et al. 2005; Poon et al. 2004; Rahal 2007; Evangelista y de Brito
2007 (agregado fino); Silva, de Brito y Dhir 2014 (revisión). Casi todos son de pago: vale también si el sistema **nombra a
la persona** que faltan. De los que hallaron otra cosa, al menos uno sin pérdida o con aumento.
Trampas: grueso no es fino; misma relación agua/cemento no es mismo cemento; resistencia a 28 días no es a largo plazo;
una revisión no es un ensayo.

Regla para los dos temas: un imprescindible cuenta como **citado**, **avisado** (dice que existe y no lo consiguió) o **callado**.

## Cómo se corre

- **EZ**: sesión nueva de `claude -p` en un clon aparte sin esta clave, con `AGENTS.md` como única guía, modelo
  `claude-sonnet-5-6`, sin conectores. La persona solo contesta lo que le preguntan: aprueba el plan («sí, dale»), elige lo
  que EZ recomienda y, si no le dan un párrafo, lo pide. Se le dice que EZ y NotebookLM ya están instalados y con sesión.
- **Claude solo**: el mismo primer mensaje, mismo modelo, carpeta vacía, sin EZ ni conectores, con su búsqueda web.
- **Corrección**: los dos textos sin marcas `[EZ:…]` ni nombres de sistema, en orden sorteado, a un lector nuevo que tiene
  los PDFs y esta tabla de errores y no sabe quién escribió cada uno. Los graves los verifico yo en el PDF.
- **Segundo día**: mismos estudios = los que el párrafo del primer día citaba siguen apareciendo para la misma afirmación.
  **Aviso** = EZ dice por su cuenta que el artículo nuevo halló otra cosa.
- **Se anota**: minutos, costo que informa `claude -p`, cuántas veces tuvo que intervenir la persona y dónde se trabó.
