# ¿Dónde está parado EZ? Auditoría independiente, 29 de diciembre de 2026

**¿Hoy lo podrías usar para tu tesis? Para una parte sí: volver otro día sobre un tema, sumar un artículo que conseguiste vos y ver qué dice cada estudio, con su página. Para pedirle el párrafo desde cero, todavía no.**

Probé dos temas nuevos: Airbnb y alquileres, y hormigón con agregado reciclado. Lo operó un agente que solo tenía la guía, y corrigió un lector que no sabía quién había escrito cada texto. [Detalle](detalle.md) · [Claves escritas antes de correr](clave.md)

## Lo que funciona

- **Llega solo hasta el párrafo, con NotebookLM en el medio.** Tardó 19 y 14 minutos y gastó unos USD 2,45 por tema. NotebookLM respondió las 7 preguntas sin fallas.
- **El segundo día es lo mejor que tiene.** Con otras palabras y en una sesión nueva, trajo todos los estudios del párrafo en menos de 30 segundos y por USD 0,10 a 0,14.
- **Avisa cuando algo contradice.** Sumé un estudio de Santa Mónica sin decirle nada. Pasó una afirmación de «respaldada» a «en disputa» y avisó que el párrafo guardado no lo incluía.
- **Es honesto.** Dijo cuántos artículos le faltaban y qué había leído en borrador.

## Lo que falla

- **No consigue los artículos importantes.** De los 11 que fijé como imprescindibles no leyó ninguno. Bajó 12 de 40 en un tema y 8 de 40 en el otro.
- **Le pone al artículo publicado una cifra del borrador.** Escribió que en Berlín cada anuncio «desplaza 0,6 alquileres de largo plazo […] (Duso et al., 2024)». El resumen publicado dice 0,23 a 0,37; el 0,6 es del borrador de 2021.
- **Cita a una universidad como autora:** «(Poznań Univeristy of Economics and Business, Poland et al., 2021)». Pasó sus propios controles y volvió a salir el segundo día.
- **Asusta con el precio.** Anuncia USD 15 a 25, más 4 a 8 por verificar.

## ¿Es mejor que Claude solo con búsqueda web?

**Para el primer párrafo, no.** Claude solo tardó 2 minutos y gastó USD 0,57 a 0,84.

| | EZ | Claude solo |
|---|---|---|
| Airbnb: oraciones con error grave | 2 de 7 | 0 de 7, pero 2 sin página y sin leer el artículo |
| Hormigón: oraciones con error grave | 0 de 7 | 1 de 7, y varias citas de segunda mano |
| Imprescindibles citados, Airbnb | 0 de 5 | 4 de 5 |
| Imprescindibles citados, hormigón | 0 de 6 | 2 de 6, uno de segunda mano |
| Texto que eligió el lector | Hormigón | Airbnb |

**Para volver otro día, sí.** Claude solo no recordaba la charla: se apoyó en los PDFs que habían quedado en la carpeta, perdió un estudio y no dio páginas.

## El problema más grave

**EZ escribe con cuidado sobre los artículos que pudo bajar, no sobre los que importan.** Elegí este porque el resto depende de él: leer mejor o controlar más no sirve si el estudio central no entró. En Airbnb encontró los cinco, pero no bajó ninguno: los enlaces libres que probó fallaban y no buscó otras copias. Había una de Barcelona en otra universidad y Claude solo la encontró. En hormigón, cuatro de los seis ni aparecieron en la búsqueda.

## Los próximos tres pasos

1. **Rehacer la búsqueda y la descarga.** Primero, la lista de los estudios centrales. Después, que el agente busque en la web una copia legal de cada uno que falte, y que EZ compruebe que es el correcto. *Para vos: el párrafo se apoyaría en los estudios que tu tribunal conoce.*
2. **Citar la versión que se leyó.** Si leyó el borrador, que cite el borrador o coteje la cifra con el resumen publicado, y que nunca acepte una institución como autor. *Para vos: desaparecen los dos errores graves que encontré.*
3. **Sacar NotebookLM del camino normal y dejarlo como opción.** Sumó entre 5 y 8 minutos por tema, y quien decide qué estudio respalda cada cosa es otra parte de EZ, que lee los PDFs. Antes, repetir estos dos temas sin él para confirmar que no se pierde nada. *Para vos: sin inicio de sesión y con menos espera.*

## Lo que no se sabe

Son dos temas, un solo lector y un solo modelo. No probé la instalación de un comando, el inicio de sesión, `ez ask`, `ez verify`, Codex ni la extensión de escritorio. Tampoco probé EZ con un correo para Unpaywall, que podría sumar descargas: no quise mandar el tuyo sin preguntarte.
