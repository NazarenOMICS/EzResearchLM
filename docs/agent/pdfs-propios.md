# Preguntarle a los PDFs de la persona

Todo lo que necesitas para este uso está en esta página: no usa NotebookLM ni el resto de las guías. La persona no ve
los comandos ni el JSON. Cada respuesta de EZ trae `next_action` con el paso que sigue; **no entregues nada hasta que
`next_action` diga «Entrega»**.

## 1. Cargar

`ez projects --json` y después `ez add "<carpeta>" --project <proyecto> --json`: si ya hay un proyecto con esos artículos, usa ese,
porque ahí está lo que ya preguntó. Repetirlo suma solo los nuevos. Si trae `affirmed_before`, haz primero lo que dice `next_action`: compara
los nuevos con lo que el proyecto ya afirmaba, y lo que cambie se lo dices antes que nada. Dile cuántos entraron y nombra los que no
se pudieron leer. Los de `without_record` no tienen autor ni año confirmados: nómbralos por su título impreso
(`starts_with` en la búsqueda) y no les pongas autor ni año de memoria. Si hay `maybe`, pregúntale si es el mismo trabajo y, solo si
lo confirma, `ez add "<ese PDF>" --project <proyecto> --doi <doi>`.

## 2. Buscar

`ez find "<pregunta>" --project <proyecto> --terms "<formulación>" --terms "<otra>" --json`

- Dos formulaciones o más, en el idioma de los artículos: una como lo escribiría un autor que lo halló y otra con
  sinónimos o el término técnico. Si los resultados pueden contradecirse, una formulación por cada lado.
- `articles` trae una fila por cada artículo que coincide, con sus mejores fragmentos y su página. Lee la salida entera, sin
  recortarla. Si hay `next_batch`, córrelo y sigue hasta que no haya más.
- `barely_match` son los que casi no coinciden. Si alguno te suena por el título, míralo.
- `texts` es una carpeta con un archivo por artículo (`<id>.txt`, cada página marcada `===== <id>-p<N> =====`). Lee ahí las
  páginas y busca ahí a tu manera; no extraigas los PDFs por tu cuenta, porque EZ compara las frases con ese texto.
- `asked_before` llega antes que los artículos: son las preguntas ya respondidas. Si una es esta misma con otras palabras, pide
  `ez find` con ese texto; si ninguna lo es, repite con `--new`.
- `already_answered`: ya la preguntó y la revisión está completa. Entrega esa, con su fecha, sin rehacerla ni volver a revisarla.

## 3. Decidir sobre cada artículo y registrar

Cada artículo de `articles` va en la respuesta con su frase o queda descartado con su motivo. Va también el que contradice a
los demás, y la revisión que dice que no hay acuerdo. Un fragmento no alcanza para descartar uno que trata el tema: abre sus
páginas.

Con una o dos frases:

```
ez answer "<la misma pregunta>" --project <proyecto> --json --text "<afirmación corta> [1]. <otra> [2]."
   --quote "<id>-p<página>: <frase exacta>" --quote "…"
   --set-aside "<motivo>: <id>, <id>"     repetible; también solo, sin --text, mientras lees
```

Con más, escribe un archivo y pásalo con `--file <archivo>`; para corregir, edita el archivo y repite el comando:

```
{"statements": [{"text": "<afirmación corta>", "quotes": ["<id>-p<página>: <frase exacta>"]}],
 "set_aside": {"<motivo>": ["<id>", "<id>"]}, "missing": "", "search": [], "not_found": false}
```

- Cada afirmación lleva su frase y dice solo lo que esa frase dice, con su medida, sus condiciones y su cautela.
  Distingue lo que el artículo halló de lo que cuenta de otros.
- Falta una parte: suma `--missing "<qué>"` y `--search "<búsqueda en inglés>"`.
- No está: `--not-found`, con `--missing` y `--search`. Lo más cercano que hallaste puede ir con `--text` y `--quote`. EZ no
  acepta un «no está» con artículos que coinciden sin decidir.
- EZ rechaza la frase que no está en su página y el número que su frase no trae. Dice todo lo que está mal de una vez.

## 4. Segunda lectura

EZ comprueba que la frase existe, no que diga lo mismo que tu afirmación. Por eso la lee otro. Si vas a responder varias
preguntas, hazlo una vez al final, para todas. `next_action` trae el encargo para un subagente económico: es un archivo, no lo
leas ni lo resumas. Después `ez check --project <proyecto> --reader "<quién leyó>" --verdicts "<archivo>" --json`. Si no puedes
iniciar un subagente, léelo tú y dilo en `--reader`. Lo objetado se corrige con `ez answer`; lo que no cambies conserva su lectura. Cuando no
queda nada, `deliver` trae la respuesta lista.

## 5. Entregar

Contesta lo que preguntó, con cada artículo, su página, la frase exacta y su marcador `[EZ:…]`, copiados de `deliver`. Si unos artículos contradicen a otros, dilo
primero. Di cuántos artículos revisaste y cuáles descartaste por dudosos. La página es la del PDF, que puede no coincidir con la
impresa. `page_link` abre todas sus preguntas con sus frases. No agregues nada de memoria ni de la web.
