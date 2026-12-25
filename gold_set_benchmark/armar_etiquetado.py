"""Arma el material para RE-ETIQUETAR el banco de recall cuando el corpus cambió.

    python gold_set_benchmark/armar_etiquetado.py --proyecto <proyecto> [--mision M2] --salida <carpeta>

El banco se etiquetó contra 18 fuentes y el corpus tiene 30, así que los veredictos esperados
describen un corpus que ya no existe. Las reglas del benchmark no permiten corregir el banco en el
lugar: esto prepara una versión nueva, que se documenta en CAMBIOS.md con su motivo.

Dos cuidados de método, porque son la diferencia entre medir algo y no medir nada:

1. **Ciego al sistema que se mide.** Esto NO llama a `ez recall` ni usa su ranking. Busca cada
   término de la pregunta en el texto de cada página, cuenta en cuántas aparece y propone las
   páginas donde más términos coinciden. Quien etiqueta decide leyendo esas páginas en el PDF, no
   mirando lo que el sistema devolvió. Si el banco se re-etiquetara con lo que el ranking
   recupera, el banco mediría al ranking contra sí mismo, que es exactamente el error que
   invalidaría la comparación.
2. **La coincidencia de palabras no es una etiqueta.** Las cuatro fallas graves medidas son
   «preguntas vecinas», donde todas las medidas léxicas dicen `covered` y nada responde. Por eso
   la salida no propone veredicto: propone qué páginas leer y deja la columna vacía.

La salida que se puede commitear lleva identificadores, páginas y conteos, nunca texto de pasajes.
"""
import argparse
import csv
import importlib.util
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
if importlib.util.find_spec('ez') is None:
    sys.path[:0] = [str(ROOT / 'packages'), str(ROOT / 'packages' / 'paper_search')]

from ez.paths import data_root  # noqa: E402

GOLD = Path(__file__).resolve().parent


def questions(mission, path=None):
    with (path or GOLD / 'preguntas_recall.csv').open(encoding='utf-8-sig', newline='') as handle:
        return [r for r in csv.DictReader(handle) if not mission or r.get('mision') == mission]


def pages_of_corpus(runs_root, project):
    """{(source_id, page): set of normalized words}, from the same verified sources recall reads."""
    from ez.library import project_sources
    from ez.vault import page_cache, words
    found = {}
    for source in project_sources(runs_root, project):
        for number, text in enumerate(page_cache(runs_root, source) or [], start=1):
            found[(source['source_id'], number)] = set(words(text))
    return found


def terms_of(question):
    from ez.workspace import topic_words
    return sorted(topic_words(question))


def evidence(question, corpus):
    """Per term, where it appears; per page, how many of the question's terms it holds."""
    terms = terms_of(question)
    where = {term: sorted({source for (source, _), bag in corpus.items() if term in bag}) for term in terms}
    pages = []
    for (source, number), bag in corpus.items():
        present = [term for term in terms if term in bag]
        if present:
            pages.append({'source_id': source, 'pagina': number, 'terminos': present})
    pages.sort(key=lambda row: (-len(row['terminos']), row['source_id'], row['pagina']))
    return terms, where, pages


def write_tables(rows, out):
    with (out / 'etiquetado_terminos.csv').open('w', encoding='utf-8', newline='') as handle:
        writer = csv.writer(handle)
        writer.writerow(['id', 'termino', 'fuentes_con_el_termino', 'en_el_corpus'])
        for row in rows:
            for term in row['terminos']:
                found = row['donde'][term]
                writer.writerow([row['id'], term, len(found), 'si' if found else 'NO'])
    with (out / 'etiquetado_paginas.csv').open('w', encoding='utf-8', newline='') as handle:
        writer = csv.writer(handle)
        writer.writerow(['id', 'source_id', 'pagina', 'terminos_presentes', 'de_cuantos'])
        for row in rows:
            for page in row['paginas'][:10]:
                writer.writerow([row['id'], page['source_id'], page['pagina'],
                                 len(page['terminos']), len(row['terminos'])])


def write_worksheet(rows, out, project, total_pages, sources):
    lines = ['# Hoja de re-etiquetado del banco de recall', '',
             f'Proyecto: `{project}`. Fuentes verificadas: {sources}. Páginas: {total_pages}.', '',
             'Para cada pregunta: leé en el PDF las páginas propuestas y escribí el veredicto nuevo y la página que lo',
             'justifica. `covered` solo si alguna página responde la pregunta tal como está escrita; `thin` si el tema',
             'está y la respuesta no; `absent` si el tema no está. Una palabra que falta no prueba ausencia, y una',
             'palabra que aparece no prueba respuesta: lo que decide es la lectura.', '',
             '| id | esperado viejo | términos sin corpus | páginas propuestas | veredicto nuevo | página que lo justifica |',
             '|---|---|---|---|---|---|']
    for row in rows:
        missing = [term for term in row['terminos'] if not row['donde'][term]]
        proposed = ', '.join(f"{p['source_id']} p{p['pagina']}" for p in row['paginas'][:5]) or 'ninguna'
        lines.append(f"| {row['id']} | {row['esperado']} | {', '.join(missing) or 'ninguno'} | {proposed} |  |  |")
    (out / 'hoja_de_etiquetado.md').write_text('\n'.join(lines) + '\n', encoding='utf-8')


def main(argv=None):
    parser = argparse.ArgumentParser(description='Material para re-etiquetar el banco de recall.')
    parser.add_argument('--proyecto', required=True)
    parser.add_argument('--mision')
    parser.add_argument('--salida', type=Path, required=True)
    parser.add_argument('--runs-root', type=Path)
    args = parser.parse_args(argv)
    runs_root = args.runs_root or data_root()
    corpus = pages_of_corpus(runs_root, args.proyecto)
    if not corpus:
        raise SystemExit(f'El proyecto «{args.proyecto}» no tiene páginas verificadas que leer.')
    rows = []
    for item in questions(args.mision):
        terms, where, pages = evidence(item['pregunta'], corpus)
        rows.append({'id': item['id'], 'esperado': item['esperado'], 'terminos': terms,
                     'donde': where, 'paginas': pages})
    args.salida.mkdir(parents=True, exist_ok=True)
    write_tables(rows, args.salida)
    write_worksheet(rows, args.salida, args.proyecto, len(corpus), len({s for s, _ in corpus}))
    print(f'{len(rows)} preguntas, {len(corpus)} páginas de {len({s for s, _ in corpus})} fuentes '
          f'-> {args.salida}')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
