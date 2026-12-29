"""The paragraph that goes in the thesis: cited, with its references, and with the page behind every sentence.

The agent writes prose and markers; EZ writes every author, year and reference. A marker is not a source but a judgement
already made, one article for one statement, so EZ knows what each citation is being used for and refuses the ones that
would not hold: an article that only mentions the subject, a finding told without those that found the opposite, a figure
that none of its studies gives, a citation typed by hand.

What a program cannot check is that a sentence says what its studies say, and whoever wrote it is the worst one to tell. So a
second reader who does not know the question compares each sentence with the ones it rests on before the paragraph is
delivered, and the file keeps them side by side for the person.
"""
from hashlib import sha256
from pathlib import Path
import re

from . import design
from .contracts import ContractError, digest, now
from .library import completed, plain
from .presenter import author_list, surname

MARK = re.compile(r'\[EZ:\s*((?:en texto\s+)?)([0-9a-f]{8}(?:\s*[,;]\s*(?:EZ:\s*)?[0-9a-f]{8})*)\s*\]', re.I)
# «[EZ:a1b2c3d4, EZ:e5f6a7b8]» is what a writer puts who saw each marker on its own.
REPEATED = re.compile(r'(?<=[,;])(\s*)EZ:\s*(?=[0-9a-f]{8}\s*[,;\]])', re.I)
ANY_MARK = re.compile(r'\[EZ:[^\]]*\]')
# «(2018)», «, 2018)» and «et al.» are a citation typed by hand; «desde 2010» is a date.
BY_HAND = re.compile(r'\((?:19|20)\d\d[a-z]?\)|,\s*(?:19|20)\d\d[a-z]?\s*[);]|\bet al\b', re.I)
FIGURE = re.compile(r'(?<![\w.,-])\d+(?:[.,]\d+)*(?![\w-])')
# In the study's own sentence a figure can be stuck to its unit: «2.056-times», «70-nm».
PRINTED = re.compile(r'\d+(?:[.,]\d+)*')
ORIGINAL = re.compile(r'([^\W\d_][^()\d;]*?)[\s,(]+((?:19|20)\d\d)[a-z]?\W*')
ROLE = {'found': 'lo halló', 'partly': 'lo halló en parte', 'contradicts': 'halló lo contrario', 'no_effect': 'no halló ese efecto', 'cites': 'lo toma de otro trabajo',
        'cites_against': 'cita a otro que halló lo contrario'}
SIDES = {'found': 'for', 'partly': 'for', 'cites': 'for', 'contradicts': 'against', 'no_effect': 'against', 'cites_against': 'against'}
HOW = ('Escribe en un archivo el párrafo que responde, en prosa, solo con statements y según lo que use dice de cada una. Es un párrafo, de 150 a 250 palabras, y no un '
       'repaso de todo lo afirmado: usa las statements que responden la pregunta, cuenta cada hallazgo de un estudio una sola vez y ofrécele las demás a la persona; más largo, '
       'solo si lo pide. Empieza por una oración sin cita que responda la pregunta en conjunto (la evidencia va para un lado, está dividida o no alcanza) y une los lados '
       'con «en cambio» o «también»: es un párrafo, no una lista. Todo en su idioma, también los términos de los artículos. No escribas autores, años ni '
       'referencias: donde va una cita pon el marker del estudio, y EZ la escribe. «…aumenta la conductividad [EZ:a1b2c3d4, e5f6a7b8].» da «(García et al., '
       '2011; Li y Wu, 2015)»; «[EZ:en texto a1b2c3d4] hallaron que…» da «García et al. (2011)». Los que hallaron lo contrario van en su propia oración, con '
       'lo que hallaron, y los de no_effect también: no hallar diferencia no es hallar lo contrario. Si unos hallaron una cosa y '
       'otros otra, di con quiénes o con qué trabajó cada lado (está en quote, en reason o en study): suele ser lo que los separa. No cuentes '
       'votos («siete estudios contra tres»): di qué clase de estudio es cada uno de los que pesan (study, en articles), empezando por los primeros, que son los que más prueban, y '
       'cumple caution. by_study dice cuántos de cada clase hay de cada lado. Sin study, dilo solo si lo dice su abstract, en articles. Cada oración dice lo que dice la frase (quote) de sus estudios, con sus condiciones, y nada más; una cifra va solo si está en esa frase. '
       'Donde dice here, ese resultado no salió como dice la clase de su artículo: escríbelo según here y sin decir a cuántos. No expliques por qué difieren ni saques una conclusión si ningún estudio la dice, y si '
       'escribes «otros estudios», pon el marker de cada uno.')

LEFT_OUT = ('left_out son los que hallaron algo sobre lo mismo y el texto no nombra: si uno prueba más que otro que sí está (study), ponlo antes de que otro lo lea. ')

READER = '''Encargo: compara cada oración de este texto con los estudios que cita, de a uno. No uses nada que sepas del tema ni abras otros
archivos.

Debajo de cada oración va un [xxxxxxxx] por la oración misma y después sus estudios, cada uno con su [xxxxxxxx] y un trozo de la página, con la frase
en que se apoya la cita entre »« . Cada [xxxxxxxx] es de la ORACIÓN que tiene arriba: no le pongas lo que le falta a otra. Más abajo está cómo empieza cada artículo. Una oración puede hablar de varios: para cada uno busca lo que dice DE ÉL y contesta tres cosas:
1. ¿Halló eso? La misma relación, en el mismo sentido, sobre lo mismo que midió, con sus condiciones y su cautela.
2. ¿Es la clase de estudio que dice (experimento, encuesta, longitudinal, revisión…) y con esa gente o ese material? Míralo en CLASE, si la trae, y en cómo empieza; lo que
   dice OJO junto a su [xxxxxxxx] vale más.
3. ¿La cifra es la suya y mide lo que la oración dice que mide? Si el estudio tuvo varias partes, cuántas personas son es de la parte que dio ese
   resultado, no la suma.

Es «fiel» si nada de lo que dice de él contradice lo que ves. Resumir, traducir y nombrar una cosa con otras palabras está bien, y un dato de
contexto que no aparece en lo que tienes no alcanza para objetar.
Es «no» si la oración dice más que el estudio: suma un hallazgo, lo invierte, lo lleva a casos que no estudió, lo afirma con más seguridad,
pasa de «puede» a «es», de «se asocia» a «causa» o de lo que responden las personas a un efecto medido, cambia una cifra o lo que mide, le pone una clase de estudio que no es, o le da lo que
dijo otro. En la que dice (la oración entera) mira lo que queda sin estudio, casi siempre al final: es «no» si explica, compara o concluye algo
que ninguno de los suyos dice. No agrega nada si une o compara lo que ya está citado («en cambio», «halló lo contrario», «también»). En la que dice (por qué), la oración da una causa o saca una conclusión: es «fiel» solo si uno de sus estudios la dice,
y entonces copias tal cual su frase, la que la da y no la que cuenta el resultado; si la pone quien escribe, es «no». En la que dice (sin cita), si cuenta un hallazgo que las demás no traen; si abre el tema, une o resume lo que dicen
las demás («la evidencia está dividida»), es fiel.

Escribe en {verdicts} una línea por cada [xxxxxxxx], con todos, y nada más:
<xxxxxxxx>: fiel
<xxxxxxxx>: fiel: <la frase copiada>   (solo en las que dicen (por qué))
<xxxxxxxx>: no: <qué dice de más o distinto>
Después responde solo cuántos leíste y cuántos son «no».
'''
READ = re.compile(r'\W*([0-9a-f]{8})\W*\s*:?\s*(?:(fiel)\b\W*(.*)|no\s*[:,]\s*(\S.*))', re.S | re.I)


def initials(given):
    """«Jean-Luc M.» → «J.-L. M.»; «JM», how PubMed gives it, → «J. M.»."""
    given = str(given or '').strip()
    if re.fullmatch(r'[A-Z]{1,3}', given):
        return ' '.join(letter + '.' for letter in given)
    return ' '.join('-'.join(part[0].upper() + '.' for part in word.split('-') if part) for word in given.replace('.', '. ').split() if word[0].isalpha())


def people(source):
    """[(surname, initials)]; an institution has no initials."""
    authors = source.get('authors')
    found = []
    for author in authors if isinstance(authors, list) else author_list(source):
        family = surname(author)
        given = author.get('given') if isinstance(author, dict) else author.replace(family, '', 1).strip(' ,')
        if family:
            found.append((family, initials(given)))
    return found


def named(sources):
    """{hash: (lead, year)} as they are cited, with a, b… when two works would read the same."""
    leads = {}
    for source in sources:
        names = [family for family, _ in people(source)]
        lead = names[0] if len(names) == 1 else f'{names[0]} y {names[1]}' if len(names) == 2 else f'{names[0]} et al.' if names else None
        leads.setdefault((lead, str(source.get('year') or 's. f.')), []).append(source)
    found = {}
    for (lead, year), group in leads.items():
        group.sort(key=lambda source: plain(source.get('title')))
        for order, source in enumerate(group):
            if lead is None:
                found[source['content_sha256']] = (f'[COMPLETAR autor y año de «{source.get("title")}»]', None)
            else:
                found[source['content_sha256']] = (lead, year + ('abcdefghijklmnopqrstuvwxyz'[order % 26] if len(group) > 1 else ''))
    return found


def reference(source, year):
    """One entry of the list, in APA 7 as it is written in Spanish, with what the record has and nothing else."""
    names = [f'{family}, {letters}' if letters else family for family, letters in people(source)]
    if len(names) > 20:
        who = ', '.join(names[:19]) + ', … ' + names[-1]
    else:
        who = names[0] if len(names) == 1 else ', '.join(names[:-1]) + ' y ' + names[-1] if names else '[COMPLETAR autor]'
    title = ' '.join(str(source.get('title') or '').split()).rstrip('.') + (f': {source["subtitle"]}' if source.get('subtitle') else '')
    line = f'{who}{"" if who.endswith(".") else "."} ({year or "[COMPLETAR año]"}). {title}{"" if title.endswith(("?", "!")) else "."}'
    if source.get('journal'):
        line += f' *{source["journal"]}*'
        if source.get('volume'):
            line += f', *{source["volume"]}*' + (f'({source["issue"]})' if source.get('issue') else '')
        if source.get('pages'):
            line += f', {str(source["pages"]).replace("-", "–")}'
        elif source.get('article_number'):
            line += f', Artículo {source["article_number"]}'
        line += '.'
    if source.get('doi'):
        return line + f' https://doi.org/{source["doi"]}'
    url = str(source.get('url') or '')
    return line + ('' if source.get('journal') else ' [COMPLETAR dónde se publicó].') + (f' {url}' if re.match(r'https?://(?!openalex\.org/)', url) else '')


def original(root, source, who):
    """«Keblinski et al., 2002», when the reader named one work and the article does print it; otherwise nothing is invented."""
    from .vault import page_cache
    who = re.sub(r'\(\s*refs?\b[^)]*\)|\brefs?\.?\s*\[?\d+\]?', '', str(who or ''), flags=re.I).strip()
    match = ORIGINAL.fullmatch(who)
    if not match:
        return None
    lead = ' '.join(match[1].replace('&', 'y').split()).strip(' ,').replace(' and ', ' y ')
    text = plain(' '.join(page or '' for page in page_cache(root, source)))
    first = plain(re.split(r' y | et al|,', lead)[0])
    return f'{lead}, {match[2]}' if first and first in text and match[2] in text else None


def sentences(text):
    """[(line number, sentence)] of the prose; headings and quotes are not sentences to be cited."""
    found = []
    for number, line in enumerate(text.splitlines()):
        # A marker written after the full stop belongs to the sentence that just ended.
        line = re.sub(r'\s*([.!?])\s*(\[EZ:(?!\s*en texto)[^\]]*\])(?!\s*(?:[.,;]|[a-záéíóúñ]))', r' \2\1', line.strip())
        found += [(number, part) for part in re.split(r'(?<=[.!?])\s+(?=[^\W\d_]|[«"¿¡\[(])', line) if part]
    return found


def opposite(record, one, other):
    """Whether two statements are the two sides of one question: at least two studies read for both, and each found one and the contrary of the other."""
    roles = {one: {}, other: {}}
    for row in record['pairs'].values():
        if row['statement'] in roles and row['kind'] in ('found', 'contradicts'):
            roles[row['statement']][row['sha']] = row['kind']
    both = roles[one].keys() & roles[other].keys()
    return one != other and len(both) > 1 and all(roles[one][sha] != roles[other][sha] for sha in both)


# «Other experiments and comparisons also found reductions, and in a survey 90% (…) [one marker]»: the others were nobody's (2026-12-29).
GROUP = re.compile(r'(?<!\bde )(?<!\bentre )\b(?:otr[oa]s|vari[oa]s|algun[oa]s|divers[oa]s|distint[oa]s|numeros[oa]s|much[oa]s|l[oa]s demás)\s+(?:\w+\s+)?(?:estudios|trabajos|experimentos|'
                   r'comparaciones|encuestas|investigaciones|artículos|ensayos|revisiones|autores|simulaciones|modelos|mediciones)\b', re.I)
# A reason, or a conclusion, is a finding too: «part of this variation is explained by the cost of using it» was said by none of the two it cited, and one of them
# had found the opposite. The second reader had let it pass, because saying «faithful» costs nothing (2026-12-29).
EXPLAINS = re.compile(r'\b(?:se explican?|explica(?:n|ría|rían|r|rse)?|se deben? a|debid[oa]s? a|a causa de|porque|por eso|gracias a|de ahí que|se atribuyen?|atribuyen?|'
                      r'(?:lo que|lo cual|esto|eso) (?:sugiere|indica|muestra|demuestra))\b', re.I)
REASON = re.compile(r'\b(?:because|due to|expla[in]\w*|attribut\w*|owing|caus\w+|driv(?:e|es|en|ing)|result(?:s|ed|ing)? (?:from|in)|le(?:d|ads?|ading) to|reasons?|therefore|thus|hence|'
                    r'mediat\w*|accounts? for|contribut\w+|since|suggest\w*|indicat\w*|show\w*|as a consequence|consequently|porque|debid[oa]s? a|se deben? a|causa\w*|explica\w*|'
                    r'atribu\w+|por lo tanto|sugier\w+|indica\w*|muestra\w*)\b', re.I)
COUNTED = re.compile(r'\b(?:un solo|una sola|un único|dos|tres|cuatro|cinco|seis|siete|ocho|nueve|diez|\d+)\s+(?:estudios?|trabajos?|investigaci(?:ones|ón)|artículos?)\b', re.I)


# In two of two subjects the figure of a working paper went in as the one of the article: 0.6 for 0.23 to 0.37, and 3% for 2%. EZ had both abstracts (2026-12-29).
EARLIER = re.compile(r'\b(?:versi(?:ón|ones) (?:previas?|anterior(?:es)?|preliminar(?:es)?|de \d{4})|documentos? de trabajo|borrador(?:es)?|preprints?)\b', re.I)
YEAR = re.compile(r'(?:19|20)\d\d')
SERIES = re.compile(r'\b(?:working papers?|discussion papers?|preprint|this version|documentos? de trabajo|documents? de treball)\b', re.I)


def published(root, source):
    """What the abstract of the publication says in figures, of a work EZ read in another version."""
    lines = re.split(r'(?<=[.!?])\s+(?=[A-ZÁÉÍÓÚ¿¡])', ' '.join(str(source.get('abstract') or '').split()))
    found = [line for line in lines if any(not YEAR.fullmatch(figure) for figure in PRINTED.findall(line))]
    return found if found and another_version(root, source) else []


def check(record, sources, late, text, said_in_print=lambda source: []):
    """(problems, [(line, sentence, [pairs])]): everything a program can tell is wrong with the draft, all at once."""
    from .support import standing
    known = {source['content_sha256']: source for source in sources}
    problems, rows, used, cited = [], [], {}, {}
    for number, sentence in sentences(text):
        short = f'«{" ".join(ANY_MARK.sub("", sentence).split())[:70]}…»'
        pairs = []
        for mark in ANY_MARK.findall(sentence):
            match = MARK.fullmatch(mark)
            if not match:
                problems.append(f'{mark}: no es el marker de un estudio de statements. Si hace falta decir eso, agrega la afirmación con ez support --say y que se lea.')
                continue
            group = re.split(r'\s*[,;]\s*', match[2].lower())
            sides = {}
            for name in group:
                row = record['pairs'].get(name)
                if not row or row['sha'] not in known or row['statement'] not in record['statements']:
                    problems.append(f'{name}: no existe en este proyecto. Copia el marker de statements.')
                elif row['kind'] not in ROLE:
                    problems.append(f'{name}: {row["citation"]} ' + ('habla del tema y no dice eso' if row['kind'] == 'mentions' else f'es dudoso ({row["reason"]})')
                                    + ': no se cita.')
                else:
                    pairs.append(name)
                    used.setdefault(row['statement'], set()).add(row['kind'])
                    cited.setdefault(row['statement'], set()).add(row['sha'])
                    sides.setdefault(row['statement'], set()).add(SIDES[row['kind']])
            if any(len(side) > 1 for side in sides.values()):
                problems.append(f'{mark}: en la misma cita van estudios que hallaron una cosa y estudios que hallaron la contraria. Sepáralos y di qué halló cada uno.')
        if named := re.search(r'[:;,(]\s*(\[EZ:(?!en texto)([^\]]+)\])\s+[a-záéíóúñ]', sentence):
            problems.append(f'{short}: {named[1]} hace de sujeto. Para nombrar al estudio ahí, [EZ:en texto {named[2]}]; si no, el marker va después de lo que halló.')
        if (first := MARK.match(sentence)) and not first[1].strip():
            problems.append(f'{first[0]}: empieza una oración. Para nombrar al estudio en ella, [EZ:en texto {first[2]}]; si no, el marker va al final.')
        if BY_HAND.search(ANY_MARK.sub(' ', sentence)):
            problems.append(f'{short}: tiene una cita escrita a mano. Saca el autor y el año y pon el marker; para nombrarlo en la oración, [EZ:en texto <id>].')
        prose = ANY_MARK.sub(' ', sentence)
        if pairs and (group := GROUP.search(sentence)):
            # A review, or who tells it of others, can stand for several.
            after = {name for mark in MARK.finditer(sentence, group.end()) for name in re.split(r'\s*[,;]\s*', mark[2].lower())} & set(pairs)
            rows_after = [record['pairs'][name] for name in after]
            if len({row['sha'] for row in rows_after}) < 2 and not any(
                    row['kind'] in ('cites', 'cites_against') or record.get('studies', {}).get(row['sha'], {}).get('kind') in ('sintesis', 'revision') for row in rows_after):
                problems.append(f'{short}: dice «{group[0]}» y no cita a dos. Pon el marker de cada uno de los que lo hallaron, o saca esa parte.')
        if not pairs and len(sentence) >= 40 and (why := EXPLAINS.search(prose)):
            problems.append(f'{short}: «{why[0]}» da una causa o una conclusión y no cita a nadie. Pon el marker del estudio que la dice o sácala: cuenta con quiénes o '
                            'con qué trabajó cada uno y deja que se vea.')
        if pairs:
            # How many were studied is on the card of the study, checked against its abstract: a writer had to take out «more than 10.000» (2026-12-28).
            cards = [(design.of_quote(record, record['pairs'][name]) or {}).get('who', '') for name in pairs]
            given = {figure.replace(',', '.') for said in [*cards, *(record['pairs'][name]['quote'] for name in pairs)] for figure in PRINTED.findall(said)}
            for sha in dict.fromkeys(record['pairs'][name]['sha'] for name in pairs):
                lines = said_in_print(known[sha])
                printed = {figure.replace(',', '.') for line in lines for figure in PRINTED.findall(line)}
                own = {figure.replace(',', '.') for name in pairs if record['pairs'][name]['sha'] == sha for figure in PRINTED.findall(record['pairs'][name]['quote'])}
                given |= printed
                if lines and not EARLIER.search(prose) and (draft := [figure for figure in FIGURE.findall(ANY_MARK.sub(' ', sentence))
                                                                      if figure.replace(',', '.') in own - printed and not YEAR.fullmatch(figure)]):
                    problems.append(f'{short}: {", ".join(draft)} es de la versión previa que leyó EZ de {next(record["pairs"][name]["citation"] for name in pairs if record["pairs"][name]["sha"] == sha)}. '
                                    f'El resumen de lo publicado dice: «{" ".join(lines)[:800]}». Si habla de lo mismo, escribe esa cifra; si no, di en la oración que es de una versión previa, o saca la cifra.')
            lost = [figure for figure in FIGURE.findall(ANY_MARK.sub(' ', sentence)) if figure.replace(',', '.') not in given]
            if lost:
                problems.append(f'{short}: {", ".join(lost)} no está en la frase de ninguno de sus estudios.')
        rows.append((number, sentence, pairs))
    for name, kinds in used.items():
        found = standing(record, name)
        what = f'«{found["text"][:80]}»'
        # «It rises» and «it falls» are one question: who found the rise is already told, and asking for it again under the fall counted one study twice.
        told = set().union(*(shas for other, shas in cited.items() if opposite(record, name, other)))
        if name in late or found['state'] == 'unread':
            problems.append(f'{what}: faltan leer artículos que entraron después. Corre ez support antes de escribirla.')
        for side, other, says in (('for', ('contradicts',), 'hallaron lo contrario'), ('for', ('no_effect',), 'no hallaron ese efecto'), ('against', ('found',), 'sí lo hallaron'),
                                  ('against', () if found.get('found') else ('partly',), 'lo hallaron en parte')):
            held = [row for kind in other for row in found.get(kind, [])]
            if held and any(SIDES[kind] == side for kind in kinds) and not kinds & set(other) and not told & {record['pairs'][row['marker'][4:-1]]['sha'] for row in held}:
                problems.append(f'{what}: el borrador calla a los que {says}: ' + '; '.join(f'{row["citation"]} {row["marker"]}' for row in held) + '. Cuéntalo.')
    cited_somewhere = set().union(*cited.values()) if cited else set()
    for _, sentence, pairs in rows:
        if counted := COUNTED.search(ANY_MARK.sub(' ', sentence)):
            same = {(record['pairs'][name]['statement'], record['pairs'][name]['kind']) for name in pairs}
            if missing := sorted({row['citation'] for row in record['pairs'].values() if (row['statement'], row['kind']) in same and row['kind'] in design.OWN
                                  and row['sha'] in known.keys() - cited_somewhere}):
                problems.append(f'«{" ".join(ANY_MARK.sub("", sentence).split())[:70]}…»: dice «{counted[0]}» y hay más que lo hallaron igual: {"; ".join(missing)}. Cuéntalos o saca el número.')
    if not used and not problems:
        problems.append('El borrador no cita ningún estudio. ' + HOW)
    return list(dict.fromkeys(problems)), rows


def left_out(record, pairs):
    """The studies that found something about what the text says and that the text does not name. A paragraph has to choose; what it cannot do is choose
    in silence: «two studies found no difference» was written with three of them in hand (2026-12-28)."""
    told, kept = {record['pairs'][name]['sha'] for name in pairs}, {}
    said = {record['pairs'][name]['statement'] for name in pairs}
    for kind in design.OWN:
        for row in record['pairs'].values():
            if row['statement'] in said and row['kind'] == kind and row['sha'] not in told:
                kept.setdefault(row['sha'], (row, kind))
    cards = record.get('studies', {})
    return [{'citation': row['citation'], 'role': ROLE[kind], 'about': record['statements'][row['statement']]['text'], **({'study': design.label(design.of_quote(record, row))} if sha in cards else {})}
            for sha, (row, kind) in sorted(kept.items(), key=lambda held: design.weight(cards.get(held[0])))]


STAMP = re.compile(r'arxiv:\s?(\d{4}\.\d{4,5}(?:v\d+)?)\s*\[', re.I)


def another_version(root, source):
    """The arXiv copy, or the working paper, EZ read of a work published elsewhere, by the stamp on its first page or by where it came from. Its pages, and at times a figure, are not those of
    the publication that the reference names: 17 of the 26 articles of one question (2026-12-28). A missing DOI says nothing: open journals omit it."""
    from .vault import page_cache
    stamp = STAMP.search(' '.join((page_cache(root, source) or [''])[0].split()))
    if stamp:
        return None if '/arxiv.' in str(source.get('doi') or '').casefold() else f'arXiv:{stamp[1]}'
    title = ((source.get('provenance') or {}).get('location') or {}).get('other_version')
    if title or source.get('read_copy'):
        return f'documento de trabajo «{title}»' if title else source['read_copy']
    start, version = ' '.join((page_cache(root, source) or [])[:2]), (source.get('provenance') or {}).get('source_version')
    doi = str(source.get('doi') or '').casefold()
    if doi and doi not in ''.join(start.split()).casefold() and version != 'publishedVersion' and (
            source.get('pdf_source') == 'web' or version == 'submittedVersion' or SERIES.search(' '.join(start.split()))):
        return 'una copia sin el DOI de la publicación, que puede ser una versión previa'
    return None


def parts(row):
    """[(id, study)] of a sentence: each study is judged on its own. With one verdict for a sentence of four, two models in three readings
    let pass that it called one of them by another kind of study (2026-12-28). And the sentence as a whole, for what it says that is
    nobody's: «…, which would explain why it helps more in short tasks» closed a sentence of five faithful studies. A reason it gives is asked for apart."""
    # Those two go first, beside their sentence: after the pages of its studies, a reader gave them the fault of the next one, and the writer
    # took out the opening of the paragraph to be safe (2026-12-29).
    return [(row['id'], None), *([(because(row), None)] if row.get('why') else []),
            *{digest([row['sentence'], study['sha'], study['quote']])[:8]: study for study in row['studies']}.items()]


def because(row):
    return digest([row['sentence'], 'por qué', row['why']])[:8]


def reason_given(root, sources, row, quote):
    """What is wrong with the sentence that a reader copied as where a study gives that reason; None when it is there."""
    from .answers import CHECKED, body_pages
    from .local_pdf import locate
    from .support import as_printed
    from .vault import page_cache
    quote = ' '.join(quote.strip().strip('«»"“”').split())
    if not quote:
        return 'copia la frase del estudio que da esa causa; si ninguno la da, es «no».'
    if not REASON.search(quote):
        return 'la frase que copiaste cuenta un resultado y no da una causa. Copia la que la da; si no la hay, es «no».'
    for study in row['studies']:
        source = sources[study['sha']]
        body = body_pages(page_cache(root, source))
        page, printed = as_printed(root, source, study['page'], quote)
        if page in body and locate(printed, body, page)['level'] in CHECKED:
            return None
    return 'la frase que copiaste no está en ninguno de sus estudios. Cópiala tal cual; si no la hay, es «no».'


def compared(root, project, record, rows, sources, key, reader=None, verdicts=None, show=False):
    """Register what the second reader said and leave written what is left to compare: (readings, unread, sheet, where they write, wrong lines)."""
    from .support import around, save
    from .themes import opening
    from .vault import page_cache
    folder, wrong, given = Path(root) / 'support', [], {}
    sheet, target = (folder / f'{name}-{key}.txt' for name in ('comparar', 'fidelidad'))
    if reader:
        source = Path(verdicts) if verdicts else target
        try:
            lines = [line.strip() for line in source.read_text(encoding='utf-8-sig').splitlines() if line.strip()]
        except (OSError, UnicodeDecodeError):
            raise ContractError(f'No se puede leer {source}: ¿el lector lo escribió?') from None
        known, reasons = {name for row in rows for name, _ in parts(row)}, {because(row): row for row in rows if row.get('why')}
        for line in lines:
            match = READ.fullmatch(line)
            if match and match[2] and match[1] in reasons and (lacks := reason_given(root, sources, reasons[match[1]], match[3])):
                wrong.append(f'{match[1]}: {lacks}')
            elif match and match[1] in known:
                given[match[1]] = {'state': 'faithful' if match[2] else 'differs', **({} if match[2] else {'reason': ' '.join(match[4].split())}),
                                   'reader': ' '.join(reader.split()), 'read_at': now()}
            else:
                wrong.append(f'«{line[:60]}» ' + ('es de una oración que ya no está en el borrador.' if match else 'no tiene la forma del encargo.'))
        record = save(root, project, lambda held: held.setdefault('sentences', {}).update(given))
        source.unlink()
    held, readings = record.get('sentences', {}), {}
    for row in rows:
        said = [(held[name], study) for name, study in parts(row) if name in held]
        wrongly = sorted(((reading['reason'], study) for reading, study in said if reading['state'] == 'differs'), key=lambda row: row[1] is None)
        if len(said) == len(parts(row)):
            readings[row['id']] = {'state': 'differs' if wrongly else 'faithful', 'reader': ', '.join(dict.fromkeys(reading['reader'] for reading, _ in said)),
                                   'reason': '; '.join((f'de {study["citation"]}, ' if study else '') + reason for reason, study in wrongly)}
    left = [row for row in rows if row['id'] not in readings]
    if left:
        starts = {study['sha']: study['citation'] for row in left for study in row['studies']}
        folder.mkdir(parents=True, exist_ok=True)
        sheet.write_text(
            READER.format(verdicts=target) + '\n\nORACIONES\n\n'
            + '\n\n'.join('\n'.join([f'ORACIÓN: {row["sentence"]}', *(
                f'[{name}] {study["citation"]}, p. {study["page"]}, {study["role"]}' + (f' ({study["detail"]})' if study.get('detail') else '') + (f'. OJO: {study["here"]}' if study.get('here') else '') + ': '
                + around(root, sources[study['sha']], study['page'], study['quote'])
                + (f' [EL RESUMEN PUBLICADO DICE: «{" ".join(study["published"])[:800]}»; vale la cifra de ahí]' if study.get('published') else '') if study else f'[{name}] (por qué: «{row["why"]}»)' if row.get('why') and name == because(row)
                else f'[{name}] ({"la oración entera" if row["studies"] else "sin cita"})' for name, study in parts(row))])
                for row in left)
            + '\n\nCÓMO EMPIEZA CADA ARTÍCULO\n\n' + '\n\n'.join(f'{name}: ' + (f'CLASE: {design.label(card)}. ' if (card := record.get('studies', {}).get(sha)) else '')
                                                              + opening(sources[sha], page_cache(root, sources[sha])) for sha, name in starts.items()) + '\n', encoding='utf-8')
    return readings, len(left), sheet.read_text(encoding='utf-8') if show and left else str(sheet), str(target), wrong


def refused(problems):
    return {'kind': 'paragraph', 'valid': False, 'problems': problems,
            'next_action': 'Corrige el borrador y vuelve a comprobarlo; no lo entregues así. No cambies un marker por otro para que pase: si ningún estudio lo dice, saca la oración.'}


def compose(root, project, text, sources, label, lookup, title=None, reader=None, verdicts=None, show=False):
    """The paragraph with its citations and references written, saved in the reports of the project once a second reader has compared
    it with its studies; or what has to be fixed, or what is left to compare."""
    from .deliver import export_bibliography
    from .support import borrowed, current, outdated, report_file, save
    from .workspace import ensure, link
    record = current(root, project, sources)
    problems, rows = check(record, sources, outdated(root, project, sources), REPEATED.sub(r'\1', text), lambda source: published(root, source))
    if problems:
        return refused(problems)
    pairs = list(dict.fromkeys(name for _, _, held in rows for name in held))
    by_hash = {source['content_sha256']: source for source in sources}
    cited = completed(root, [by_hash[sha] for sha in dict.fromkeys(record['pairs'][name]['sha'] for name in pairs)], lookup)
    names = named(cited)
    by_hash = {source['content_sha256']: source for source in cited}
    second_hand, by_original = [], {}
    for name in pairs:
        row = record['pairs'][name]
        if row['kind'] in ('cites', 'cites_against'):
            by_original[name] = original(root, by_hash[row['sha']], row.get('who'))
            second_hand.append({'original': row.get('who'), 'read_in': ', '.join(filter(None, names[row['sha']]))})

    def write(match, told=()):
        held = list(dict.fromkeys(re.split(r'\s*[,;]\s*', match[2].lower())))
        if match[1].strip():
            parts = []
            for name in held:
                lead, year = names[record['pairs'][name]['sha']]
                parts.append(lead + (f' ({year})' if year else ''))
            parts = list(dict.fromkeys(parts))
            return parts[0] if len(parts) == 1 else ', '.join(parts[:-1]) + ' y ' + parts[-1]
        parts = []
        # Named in the sentence itself, its year is already there: APA does not repeat it in parentheses.
        held = [name for name in held if name in by_original or record['pairs'][name]['sha'] not in told]
        if not held:
            return ''
        for name in held:
            where = ', '.join(filter(None, names[record['pairs'][name]['sha']]))
            parts.append((f'{by_original[name]}, citado en {where}' if by_original[name] else f'citado en {where}') if name in by_original else where)
        return '(' + '; '.join(sorted(dict.fromkeys(parts), key=plain)) + ')'

    def study(name):
        row = record['pairs'][name]
        detail = row.get('reason') or row.get('who')
        lines = published(root, by_hash[row['sha']])
        return {'citation': ', '.join(filter(None, names[row['sha']])), 'sha': row['sha'], **({'published': lines} if lines else {}), 'page': row['page'], 'role': ROLE[row['kind']], 'quote': row['quote'],
                **({'detail': detail} if detail else {}), **({'here': how} if (how := design.here(record, row)) else {}), **({'study': design.label(card)} if (card := design.of_quote(record, row)) else {})}

    def reason_of(sentence, held):
        """The words with which a sentence gives a reason that is not already what its statement says."""
        why = held and EXPLAINS.search(ANY_MARK.sub(' ', sentence))
        return why[0] if why and not any(EXPLAINS.search(record['statements'][record['pairs'][name]['statement']]['text']) for name in held) else None
    lines, trace = {}, []
    for number, sentence, held in rows:
        told = {record['pairs'][name]['sha'] for mark in MARK.finditer(sentence) if mark[1].strip() for name in re.split(r'\s*[,;]\s*', mark[2].lower())}
        written = re.sub(r'\s+([.,;:])', r'\1', MARK.sub(lambda mark: write(mark, told), sentence))
        written = re.sub(r'(?<=\S) {2,}', ' ', written) if told else written
        lines.setdefault(number, []).append(written)
        if held or len(sentence) >= 40 and not sentence.startswith(('#', '>', '|')):
            # With its studies: if one of them is read again and says something else, the sentence is compared again.
            trace.append({'id': digest([sentence, [[name, record['pairs'][name]['quote']] for name in held]])[:8], 'sentence': written, 'studies': [study(name) for name in held],
                          **({'why': why} if (why := reason_of(sentence, held)) else {})})
    used, without = sorted({record['pairs'][name]['statement'] for name in pairs}), left_out(record, pairs)
    key = digest([label, used])[:8]
    readings, left, sheet, target, wrong = compared(root, project, record, trace, by_hash, key, reader, verdicts, show)
    again = f'ez draft {label if label != project else "--project " + project} --check <borrador>'
    objected = [f'«{row["sentence"]}»: quien la comparó con sus estudios la objeta: {readings[row["id"]]["reason"]}' for row in trace
                if readings.get(row['id'], {}).get('state') == 'differs']
    if objected:
        value = refused(objected)
        value['next_action'] = ('Mira cada objeción con la frase del estudio y corrige la oración para que diga eso y no más. Si crees que la objeción está mal, no la '
                                'discutas: escribe la oración más cerca de la frase. ' + f'Después {again}: solo se vuelve a leer lo que cambió.')
        return value
    if left:
        return {'kind': 'paragraph', 'valid': True, 'ready': False, 'unread': left, **({'rejected': wrong} if wrong else {}), 'sheet': sheet, **({'left_out': without} if without else {}),
                'next_action': (LEFT_OUT if without else '') + f'Las citas están bien. Falta que otro compare cada oración con cada uno de sus estudios: dale a un subagente de un modelo intermedio, no el más económico, solo esto, «Lee {"el texto de sheet" if show else sheet} y haz '
                               f'lo que dice al comienzo», y después {again} --reader "<qué modelo leyó>". Sin subagentes, compáralo tú y dilo en --reader. No entregues el texto antes.'}
    cut = [{'pair': name, 'citation': row['citation'], 'page': row['page'], 'quote': row['quote'], 'goes_on': rest} for name in pairs
           if (row := record['pairs'][name])['kind'] in ('found', 'contradicts', 'no_effect') and (rest := borrowed(root, by_hash[row['sha']], row['page'], row['quote']))]
    prose = '\n\n'.join(' '.join(lines[number]) for number in sorted(lines))
    listed = sorted(cited, key=lambda source: (plain((people(source) or [(source.get('title'), '')])[0][0]), str(names[source['content_sha256']][1])))
    references = [reference(source, names[source['content_sha256']][1]) for source in listed]
    bare = [row['sentence'] for row in trace if not row['studies']]
    gaps = [line for line in references if '[COMPLETAR' in line]
    who = ', '.join(dict.fromkeys(readings[row['id']]['reader'] for row in trace))
    copies = [{'citation': ', '.join(filter(None, names[source['content_sha256']])), 'read': copy} for source in listed
              if source.get('doi') and (copy := another_version(root, source))]
    body = [f'# {title or "Párrafo citado"}', '', prose, '', '## Referencias', '', *(part for line in references for part in (line, '')),
            '## De dónde sale cada oración', '',
            'Para revisar antes de usarlo; no va en el texto. Un lector automático, no una persona, decidió qué hizo cada estudio; EZ comprobó que cada frase '
            f'esté en esa página del PDF. Después se comparó cada oración con las frases de sus estudios ({who}).', '']
    if copies:
        body += ['De estos EZ leyó otra versión y la referencia es la de la publicación, donde la página y alguna cifra pueden ser otras. Míralas ahí '
                 'antes de citar una página o una frase textual: ' + '; '.join(f'{row["citation"]} ({row["read"]})' for row in copies) + '.', '']
    if without:
        body += ['El párrafo no nombra a otros estudios que hallaron algo sobre lo mismo: ' + '; '.join(f'{row["citation"]} ({row["role"]}' + (f'; {row["study"]}' if row.get('study') else '') + ')'
                                                                                                        for row in without) + '.', '']
    absent = not_read(root, project, sources)
    if absent:
        body += ['Estudios centrales que EZ no pudo leer y el párrafo no recoge: '
                 + '; '.join(f'{row["citation"]}, «{row["title"]}»' + (f' ({row["doi_url"]})' if row.get('doi_url') else '') for row in absent) + '.', '']
    for row in trace:
        if row['studies']:
            body += [f'**{row["sentence"]}**', '']
            body += [f'- {s["citation"]}, p. {s["page"]}: {s["role"]}' + (f' ({s["detail"]})' if s.get('detail') else '') + f'. «{s["quote"]}»' + (f' Es {s["study"]}.' if s.get('study') else '') for s in row['studies']]
            body.append('')
    content = '\n'.join(body).rstrip() + '\n'
    folder = Path(ensure(root, project)['reports'])
    before = record.get('paragraphs', {}).get(key)
    # Correcting a draft replaces its paragraph; one the person has already touched stays as they left it.
    file = report_file(root, project, before) if before else folder / f'{now()[:10]}-parrafo-{key}.md'
    if file.is_file() and (not before or sha256(file.read_bytes()).hexdigest() != before['sha256']):
        file = next(path for n in range(2, 1000) if not (path := folder / f'{now()[:10]}-parrafo-{key}-{n}.md').exists())
    file.write_text(content, encoding='utf-8', newline='\n')
    file.with_suffix('.bib').write_text(export_bibliography(listed), encoding='utf-8')

    def keep(held):
        held.setdefault('paragraphs', {})[key] = {'file': file.name, 'sha256': sha256(file.read_bytes()).hexdigest(), 'statements': used, 'at': now(),
                                                  'pairs': {name: record['pairs'][name]['kind'] for name in pairs}}
    save(root, project, keep)
    return {'kind': 'paragraph', 'valid': True, 'ready': True, 'text': prose, 'references': references,
            **({'second_hand': second_hand} if second_hand else {}), **({'may_be_second_hand': cut} if cut else {}), **({'incomplete_references': gaps} if gaps else {}),
            **({'other_versions_read': copies} if copies else {}), **({'sentences_without_study': bare} if bare else {}), **({'left_out': without} if without else {}),
            **({'key_not_read': absent} if absent else {}), 'compared_by': who,
            'file': str(file), 'file_link': link(file), 'bibtex_link': link(file.with_suffix('.bib')),
            'next_action': ('Los de may_be_second_hand figuran como hallazgo propio y en la página su frase sigue con una cita a otro trabajo (goes_on): si lo toma de '
                            'otro, corrige ese juicio con una línea «<pair>: cita en contra a <quién> | p<N>: <frase>» (o «cita a») en un archivo, ez support con '
                            '--verdicts <archivo> --reader "<quién>", y vuelve a comprobar. ' if cut else '')
                           + 'Copia en tu respuesta text y todas las references tal cual, sin cambiar una cita ni abreviar autores, títulos o revistas: van a la tesis. Y file_link: ahí está de dónde sale cada oración. '
                           + ('Dile que lo de second_hand es de segunda mano y falta leer el original. ' if second_hand else '')
                           + ('Dile que de los de other_versions_read se leyó otra versión (read), no la publicada: antes de citar una página o una cifra, que la mire en la publicada. ' if copies else '')
                           + ('Dile antes que nada qué estudios centrales faltan porque EZ no los pudo leer (key_not_read, con su enlace): si consigue uno, se suma con ez add. ' if absent else '')
                           + ('Dile qué estudios quedaron afuera (left_out), por si quiere alguno. ' if without else '')
                           + ('Dile qué hay que completar a mano en incomplete_references; no lo completes de memoria. ' if gaps else '')
                           + 'Dile también que qué hizo cada estudio, y que cada oración diga lo mismo, lo decidieron lectores automáticos.'}


def not_read(root, project, sources):
    """The key works that are missing, as the person would look for them."""
    from .library import key_not_read
    from .support import cite
    return [{'citation': cite(source), 'title': source.get('title'), **({'doi_url': f'https://doi.org/{source["doi"]}'} if source.get('doi') else {})}
            for source in key_not_read(root, project, sources)]


def material(root, project, sources, names):
    """What there is to write a paragraph from."""
    from .support import USE, cite, current, outdated, standing
    record, late = current(root, project, sources), outdated(root, project, sources)
    rows = [standing(record, name) for name in names or record['statements']]
    if not rows:
        raise ContractError(f'El proyecto {project} todavía no tiene nada afirmado. Empieza por ez support --project {project}.')
    # Who only mentions the subject cannot be cited: here it would be an invitation.
    rows = [{k: v for k, v in row.items() if k not in ('mentions', 'unsure', 'changes', 'articles_that_do_not_speak_of_it')} for row in rows]
    waiting = [row['id'] for row in rows if row['id'] in late or row['state'] == 'unread']
    # A sentence rarely says what was studied, nor how: without this, a writer called a controlled experiment «longitudinal» (2026-12-28). Its card says it
    # and, where there is none, its abstract. Only of those that found something themselves.
    from .themes import abstract
    from .vault import page_cache
    own, about = {row['citation'] for held in rows for kind in design.OWN for row in held.get(kind, [])}, {}
    for source in sources:
        if cite(source) in own:
            card = record.get('studies', {}).get(source['content_sha256'])
            about.setdefault(cite(source), []).append({'title': source.get('title'), **({'study': design.label(card)} if card else {'abstract': abstract(page_cache(root, source), 800)})})
    # Once per article, and of who takes it from someone else only from whom: what does not fit in one answer of the agent's tool (30.000 characters) it
    # cuts with a script of its own, and what it cut was the kind of study and the caution (2026-12-28).
    rows = [{k: [{x: y for x, y in study.items() if x != 'page' and (x != ('study' if k in design.OWN else 'quote') or not set(design.OWN) & set(row))} for study in v]
             if k in ROLE else v for k, v in row.items()} for row in rows]
    absent = not_read(root, project, sources)
    return {'kind': 'draft_material', 'statements': rows, 'articles': dict(sorted(about.items())), 'use': {state: USE[state] for state in dict.fromkeys(row['state'] for row in rows)},
            **({'not_ready': waiting} if waiting else {}), **({'key_not_read': absent} if absent else {}),
            'next_action': ('Los de key_not_read son centrales y EZ no los leyó: no los cites ni escribas como si no faltara nada. ' if absent else '')
                           + ('Las de not_ready tienen artículos sin leer: corre ez support antes de usarlas. ' if waiting else '') + HOW}
