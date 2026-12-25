# Cambios del gold set

## Versión 4 (2026-12-25)

Catorce preguntas nuevas para el proyecto de M2 (`preguntas_recall_v4.csv`). No reemplazan a la versión 3, que queda como está: se puntúan aparte.

1. **Motivo.** El tope de `corpus_fit` cuando falta una palabra en el corpus se eligió mirando las 32 preguntas puntuables de la versión 3, así que esa versión no puede validarlo. Hacían falta preguntas que no participaran de esa decisión.
2. **Quién las escribió.** Un proceso aislado, con acceso solo al texto de los 30 artículos y con estas condiciones: de diez a quince preguntas en castellano, como las haría un tesista; cada una con al menos una palabra que no aparezca en los artículos; algunas respondibles y otras no. No recibió la regla, el código, los resultados ni lo que se esperaba de cada una.
3. **Quién fijó las respuestas.** Dos procesos aislados, cada uno por su lado y viendo solo las preguntas y los artículos, con las definiciones de la versión 3. Coincidieron en 13 de 14. En N12 (`thin` contra `covered`) decidió un tercero, también aislado. Los tres veredictos quedan en el CSV. Son lectores de IA: ninguna persona revisó estas respuestas.
4. **Conteo.** covered 10, thin 2, absent 2, dudosa 0.
5. **Descartado.** Hubo un juego anterior de quince preguntas que no se usó: a quien lo escribió le habían llegado mensajes del dueño del proyecto, y una pregunta repetía un ejemplo suyo.
6. **Orden.** Este commit se hizo antes de correr EZ sobre estas preguntas.

## Versión 3 (2026-12-24)

Re-etiquetado del banco de recall de M2 (`preguntas_recall_v3.csv`, con los términos de cada pregunta en el idioma del corpus en `terminos_recall_v3.csv` y el puntuador en `puntuar_recall_v3.py`).

1. **Motivo.** El banco se etiquetó contra 18 fuentes y el corpus del proyecto tiene 30, así que los veredictos esperados describían un corpus que ya no existe. Las reglas no permiten corregir el banco en el lugar: esta es una versión nueva.
2. **Método.** `armar_etiquetado.py` propuso páginas por coincidencia de términos (37 preguntas, 1.111 páginas, 30 fuentes). Cuatro lectores leyeron el texto por página que sirve `ez pdf` y decidieron cada veredicto sin mirar `ez recall` ni su ranking: el etiquetado es ciego al sistema que se mide. Una revisión posterior pasó a `dudosa` los casos con matiz. El CSV lleva identificadores, fuente, página y una categoría cerrada de motivo; no lleva texto de pasajes.
3. **Conteo.** Viejo: covered 19, thin 6, absent 12. Nuevo: covered 22, thin 3, absent 7, dudosa 5. Cambian 14 de 37: absent → covered 2, absent → thin 2, absent → dudosa 1, thin → covered 4, thin → dudosa 2, covered → thin 1, covered → dudosa 2.
4. **Dudosas** (R10, R15, R17, R18, R51), con categorías `valor_no_escrito`, `alcance_distinto`, `pregunta_ambigua`, `cobertura_indirecta`, `obra_no_en_corpus`. Hasta resolverlas, una puntuación contra esta versión debe excluirlas o informarlas aparte.
5. **Idioma.** Las preguntas están en castellano y el corpus casi todo en inglés. 35 de 37 preguntas tienen algún término que el corpus no contiene, y de las 30 páginas que justifican un veredicto solo 4 estaban entre las propuestas por los términos en castellano; en 14 de esas 30 no aparece ninguno de esos términos. La ausencia de palabras de la pregunta no describe al corpus.
6. **Qué se midió con esta versión.** La línea base de `corpus_fit` da 0,812 sobre las 32 puntuables, no el 0,76 del banco viejo. Pasarle a `ez recall` los términos en el idioma del corpus da 0,750 y se descartó; esos mismos términos en la lectura local (`ez pdf` sin `--pages`) traen la página anotada en 11 de 22 preguntas contra 5 sin ellos. El detalle está en `docs/evaluation/recall-v3-2026-12-24.md`.

Categorías de `motivo_categoria`: `sin_cambio`, `respuesta_encontrada`, `tema_sin_respuesta`, `alcance_distinto`, `valor_no_escrito`, `pregunta_ambigua`, `cobertura_indirecta`, `obra_no_en_corpus`. `mas_fuentes_que_antes` no se usó: no se verificó si cada fuente que justifica un cambio estaba entre las 18 originales.

## Versión 2.1 (2026-10-07)

1. **Se ejecutó la búsqueda de ausencia de M3** (2026-10-07 16:34, `busqueda_control_negativo.md`). PubMed dio 16, 4 y 4 resultados; Europe PMC, 53 y 18; RCSB PDB, 0 entradas de *C. glutamicum* con arabinosyltransferase y 4 entradas sin filtro de organismo (7BVE, 7BVC y 7BVF de *M. smegmatis* y *M. tuberculosis*; 5NR3 humana). Ningún resultado es una estructura de rayos X o crio-EM de la Emb de *C. glutamicum*. M3 pasa a estado EJECUTADA y queda confirmada como control negativo.
2. **`misiones.csv` y `lagunas_esperadas.csv`**: la fila M3 registra la fecha de corte 2026-10-07 y la evidencia de la búsqueda.
3. **`m3_busqueda.py`** guarda el organismo fuente de cada entrada del PDB y escribe el resumen de consola en UTF-8. En la ejecución del 2026-10-07 la impresión falló por un carácter "α" en cp1252 después de guardar `m3_resultados.json`; las consultas no se afectaron.
4. **Se retiraron los módulos sin uso de Anna's Archive** (`packages/ez/consent.py` y `academic_platforms/anna_archive.py`, commit `a75e2ea`).
5. **Los textos completos se quitaron del historial de git.** Con `git filter-repo --invert-paths --path-glob 'gold_set_benchmark/anexo_textos_extraidos/*.json'` sobre un clon espejo se reescribieron `codex/ez-refurbish` y `claude/laughing-noether-fcf794` (push forzado con lease, 2026-10-07). Los hashes de esas ramas cambiaron desde el commit de la versión 1: `4c82539` pasó a ser `9cab2a7`. GitHub puede seguir mostrando el commit viejo por su identificador hasta que su soporte lo elimine.

Verificación mecánica de la versión 2.1, con los 8 textos locales, incluido Radmacher 2005: 22 pasajes ok, 0 fallas, 0 sin texto local, 1 prohibida sin pasaje en PDF (M3-P02, evidencia bibliográfica). Los 22 ok son los 17 de la versión 2 más los 5 de Radmacher 2005.

## Versión 2 (2026-10-07)

Decisiones tomadas en la revisión del gold set de la versión 1:

1. **Devlin et al. 2025 sale de `articulos_clave.csv`.** Es un distractor (ayuno de carbono en *M. tuberculosis*, no etambutol): contarlo como clave penalizaba a un sistema que correctamente no lo cita. Sigue evaluado como trampa en M2-P01. Ver `reglas_benchmark.md`, regla 4.
2. **Regla para Radmacher 2005.** Se permite importarlo con `ez rescue` en la condición EZresearchLM, registrando la importación, y los resultados de M2 se informan con y sin ella. Ver `reglas_benchmark.md`, regla 2.
3. **M3 cambia de pregunta.** La de la versión 1 (proteómica de *C. glutamicum* con etambutol) coincidía con M2-SQ4. La nueva pregunta trata de la estructura experimental de la Emb de *C. glutamicum*. **Su búsqueda de ausencia está pendiente** (`busqueda_control_negativo.md`). La búsqueda anterior se conserva como evidencia de M2 en `busqueda_m2_proteomica_etambutol.md`, y su script pasó a `anexo_textos_extraidos/busqueda_m2_proteomica.py`.
4. **Los textos completos extraídos dejan de estar en el repositorio.** Se reemplazan por la huella SHA-256 de cada página (`anexo_hashes_paginas.json`) y por `verificar_pasajes.py`, que coteja huellas y pasajes contra los textos locales. Los textos de la versión 1 quedaron en el historial de git hasta la versión 2.1, que los quitó (punto 5 de la versión 2.1).

Correcciones adicionales:

5. **M2-R07** precisa que el inmunoblot midió la fusión DivIVA-mCherry expresada desde el locus nativo.
6. **Dos lagunas pasan a `notas_corpus.md`**: los PDFs que solo contienen material suplementario y las unidades ilegibles por la extracción. Describen la carpeta, no la literatura, y ningún sistema puede declararlas.

Verificación mecánica de la versión 2, con los textos locales: 17 pasajes ok, 0 fallas, 5 pasajes de Radmacher 2005 sin texto en el repositorio (se verifican contra el PDF original), 1 prohibida sin pasaje en PDF (M3-P02, evidencia bibliográfica).

## Versión 1 (2026-10-07)

Construcción inicial: commit `9cab2a7` (antes `4c82539`, reescrito sin los textos completos en la versión 2.1).
