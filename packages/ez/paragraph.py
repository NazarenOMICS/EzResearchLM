"""The paragraph that goes in the thesis: cited, with its references, and with the page behind every sentence.

The agent writes prose and markers; EZ writes every author, year and reference. A marker is not a source but a judgement
already made, one article for one statement, so EZ knows what each citation is being used for and refuses the ones that
would not hold: an article that only mentions the subject, a finding told without those that found the opposite, a figure
that none of its studies gives, a citation typed by hand.

What a program cannot check is that a sentence says what its studies say. For that the file keeps, under the paragraph,
each sentence beside the ones it rests on.
"""
from concurrent.futures import ThreadPoolExecutor
from hashlib import sha256
from pathlib import Path
import re
import unicodedata

from .contracts import ContractError, digest, now
from .presenter import author_list, surname
from .state import atomic_json, read_json

MARK = re.compile(r'\[EZ:\s*((?:en texto\s+)?)([0-9a-f]{8}(?:\s*[,;]\s*[0-9a-f]{8})*)\s*\]', re.I)
ANY_MARK = re.compile(r'\[EZ:[^\]]*\]')
# «(2018)», «, 2018)» and «et al.» are a citation typed by hand; «desde 2010» is a date.
BY_HAND = re.compile(r'\((?:19|20)\d\d[a-z]?\)|,\s*(?:19|20)\d\d[a-z]?\s*[);]|\bet al\b', re.I)
FIGURE = re.compile(r'(?<![\w.,-])\d+(?:[.,]\d+)*(?![\w-])')
ORIGINAL = re.compile(r'([^\W\d_][^()\d;]*?)[\s,(]+((?:19|20)\d\d)[a-z]?\W*')
ROLE = {'found': 'lo halló', 'partly': 'lo halló en parte', 'contradicts': 'halló lo contrario', 'cites': 'lo toma de otro trabajo',
        'cites_against': 'cita a otro que halló lo contrario'}
SIDES = {'found': 'for', 'partly': 'for', 'cites': 'for', 'contradicts': 'against', 'cites_against': 'against'}
HOW = ('Escribe en un archivo el párrafo que responde, en prosa, solo con statements y según lo que use dice de cada una. No escribas autores, años ni '
       'referencias: donde va una cita pon el marker del estudio, y EZ la escribe. «…aumenta la conductividad [EZ:a1b2c3d4, e5f6a7b8].» da «(García et al., '
       '2011; Li y Wu, 2015)»; «[EZ:en texto a1b2c3d4] hallaron que…» da «García et al. (2011)». Los que hallaron lo contrario van en su propia oración, con '
       'lo que hallaron. Cada oración dice lo que dice la frase (quote) de sus estudios, con sus condiciones, y nada más; una cifra va solo si está en esa frase.')


def plain(text):
    text = unicodedata.normalize('NFKD', str(text or '').casefold())
    return ''.join(c for c in text if c.isalnum())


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


def completed(root, sources, lookup):
    """The sources with volume, pages and structured authors from their DOI. Kept, so that a paragraph has the same references another day."""
    path = Path(root) / 'support' / 'referencias.json'
    held = read_json(path) if path.exists() else {}
    missing = [s['doi'] for s in sources if s.get('doi') and s['doi'].casefold() not in held]
    with ThreadPoolExecutor(4) as pool:
        fresh = {doi.casefold(): record for doi, record in zip(missing, pool.map(lookup, missing)) if record}
    if fresh:
        held.update(fresh)
        path.parent.mkdir(parents=True, exist_ok=True)
        atomic_json(path, held)
    result = []
    for source in sources:
        record = held.get(str(source.get('doi') or '').casefold()) or {}
        # A wrong DOI in an index would put another work's reference under a right sentence.
        same = record.get('authors') and (plain(record['title']) in plain(source.get('title')) or plain(source.get('title')) in plain(record['title']))
        result.append(dict(source, **{k: v for k, v in record.items() if v}) if same and source.get('title') else source)
    return result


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
    return line + (f' https://doi.org/{source["doi"]}' if source.get('doi') else '')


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
        line = re.sub(r'\s*([.!?])\s*(\[EZ:(?!\s*en texto)[^\]]*\])(?!\s*[.,;])', r' \2\1', line.strip())
        found += [(number, part) for part in re.split(r'(?<=[.!?])\s+(?=[^\W\d_]|[«"¿¡\[(])', line) if part]
    return found


def check(record, sources, late, text):
    """(problems, [(line, sentence, [pairs])]): everything a program can tell is wrong with the draft, all at once."""
    from .support import standing
    known = {source['content_sha256'] for source in sources}
    problems, rows, used = [], [], {}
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
                    sides.setdefault(row['statement'], set()).add(SIDES[row['kind']])
            if any(len(side) > 1 for side in sides.values()):
                problems.append(f'{mark}: en la misma cita van estudios que hallaron una cosa y estudios que hallaron la contraria. Sepáralos y di qué halló cada uno.')
        if BY_HAND.search(ANY_MARK.sub(' ', sentence)):
            problems.append(f'{short}: tiene una cita escrita a mano. Saca el autor y el año y pon el marker; para nombrarlo en la oración, [EZ:en texto <id>].')
        if pairs:
            given = {figure.replace(',', '.') for name in pairs for figure in FIGURE.findall(record['pairs'][name]['quote'])}
            lost = [figure for figure in FIGURE.findall(ANY_MARK.sub(' ', sentence)) if figure.replace(',', '.') not in given]
            if lost:
                problems.append(f'{short}: {", ".join(lost)} no está en la frase de ninguno de sus estudios.')
        rows.append((number, sentence, pairs))
    for name, kinds in used.items():
        found = standing(record, name)
        what = f'«{found["text"][:80]}»'
        if name in late or found['state'] == 'unread':
            problems.append(f'{what}: faltan leer artículos que entraron después. Corre ez support antes de escribirla.')
        for side, other, says in (('for', ('contradicts',), 'hallaron lo contrario'), ('against', ('found',), 'sí lo hallaron')):
            held = [row for kind in other for row in found.get(kind, [])]
            if held and any(SIDES[kind] == side for kind in kinds) and not kinds & set(other):
                problems.append(f'{what}: el borrador calla a los que {says}: ' + '; '.join(f'{row["citation"]} {row["marker"]}' for row in held) + '. Cuéntalo.')
    if not used and not problems:
        problems.append('El borrador no cita ningún estudio. ' + HOW)
    return list(dict.fromkeys(problems)), rows


def compose(root, project, text, sources, label, lookup, title=None):
    """The checked paragraph with its citations and references written, saved in the reports of the project; or what has to be fixed."""
    from .deliver import export_bibliography
    from .support import borrowed, current, outdated, save
    from .workspace import ensure, link
    record = current(root, project, sources)
    problems, rows = check(record, sources, outdated(root, project, sources), text)
    pairs = list(dict.fromkeys(name for _, _, held in rows for name in held))
    if not problems:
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

        def write(match):
            held = list(dict.fromkeys(re.split(r'\s*[,;]\s*', match[2].lower())))
            if match[1].strip():
                parts = []
                for name in held:
                    lead, year = names[record['pairs'][name]['sha']]
                    parts.append(lead + (f' ({year})' if year else ''))
                parts = list(dict.fromkeys(parts))
                return parts[0] if len(parts) == 1 else ', '.join(parts[:-1]) + ' y ' + parts[-1]
            parts = []
            for name in held:
                where = ', '.join(filter(None, names[record['pairs'][name]['sha']]))
                parts.append((f'{by_original[name]}, citado en {where}' if by_original[name] else f'citado en {where}') if name in by_original else where)
            return '(' + '; '.join(sorted(dict.fromkeys(parts), key=plain)) + ')'
        cut = [{'pair': name, 'citation': row['citation'], 'page': row['page'], 'quote': row['quote'], 'goes_on': rest} for name in pairs
               if (row := record['pairs'][name])['kind'] in ('found', 'contradicts') and (rest := borrowed(root, by_hash[row['sha']], row['page'], row['quote']))]
        lines, trace = {}, []
        for number, sentence, held in rows:
            written = re.sub(r'\s+([.,;:])', r'\1', MARK.sub(write, sentence))
            lines.setdefault(number, []).append(written)
            if held:
                trace.append({'sentence': written, 'studies': [
                    {'citation': ', '.join(filter(None, names[record['pairs'][name]['sha']])), 'page': record['pairs'][name]['page'],
                     'role': ROLE[record['pairs'][name]['kind']], 'quote': record['pairs'][name]['quote'],
                     **({'detail': record['pairs'][name].get('reason') or record['pairs'][name].get('who')}
                        if record['pairs'][name].get('reason') or record['pairs'][name].get('who') else {})} for name in held]})
        prose = '\n\n'.join(' '.join(lines[number]) for number in sorted(lines))
        listed = sorted(cited, key=lambda source: (plain((people(source) or [(source.get('title'), '')])[0][0]), str(names[source['content_sha256']][1])))
        references = [reference(source, names[source['content_sha256']][1]) for source in listed]
        bare = [sentence for _, sentence, held in rows if not held and len(sentence) >= 40 and not sentence.startswith(('#', '>', '|'))]
        gaps = [line for line in references if '[COMPLETAR' in line]
        body = [f'# {title or "Párrafo citado"}', '', prose, '', '## Referencias', '', *(part for line in references for part in (line, '')),
                '## De dónde sale cada oración', '',
                'Para revisar antes de usarlo; no va en el texto. Un lector automático, no una persona, decidió qué hizo cada estudio; EZ comprobó que cada frase '
                'esté en esa página del PDF.', '']
        for row in trace:
            body += [f'**{row["sentence"]}**', '']
            body += [f'- {s["citation"]}, p. {s["page"]}: {s["role"]}' + (f' ({s["detail"]})' if s.get('detail') else '') + f'. «{s["quote"]}»' for s in row['studies']]
            body.append('')
        content = '\n'.join(body).rstrip() + '\n'
        used = sorted({record['pairs'][name]['statement'] for name in pairs})
        key = digest([label, used])[:8]
        folder = Path(ensure(root, project)['reports'])
        before = record.get('paragraphs', {}).get(key)
        # Correcting a draft replaces its paragraph; one the person has already touched stays as they left it.
        target = Path(before['file']) if before else folder / f'{now()[:10]}-parrafo-{key}.md'
        if target.is_file() and (not before or sha256(target.read_bytes()).hexdigest() != before['sha256']):
            target = next(path for n in range(2, 1000) if not (path := folder / f'{now()[:10]}-parrafo-{key}-{n}.md').exists())
        target.write_text(content, encoding='utf-8', newline='\n')
        target.with_suffix('.bib').write_text(export_bibliography(listed), encoding='utf-8')

        def keep(held):
            held.setdefault('paragraphs', {})[key] = {'file': str(target), 'sha256': sha256(target.read_bytes()).hexdigest(), 'statements': used, 'at': now()}
        save(root, project, keep)
        return {'kind': 'paragraph', 'valid': True, 'text': prose, 'references': references, 'trace': trace,
                **({'second_hand': second_hand} if second_hand else {}), **({'may_be_second_hand': cut} if cut else {}), **({'incomplete_references': gaps} if gaps else {}),
                **({'sentences_without_study': bare} if bare else {}),
                'file': str(target), 'file_link': link(target), 'bibtex_link': link(target.with_suffix('.bib')),
                'next_action': 'Antes de entregarlo compara cada sentence de trace con el quote de sus estudios: si dice algo más, más general o más seguro, corrige el '
                               'borrador y vuelve a comprobarlo. '
                               + ('Los de may_be_second_hand figuran como hallazgo propio y en la página su frase sigue con una cita a otro trabajo (goes_on): si lo toma de '
                                  'otro, corrige ese juicio con una línea «<pair>: cita en contra a <quién> | p<N>: <frase>» (o «cita a») en un archivo, ez support con '
                                  '--verdicts <archivo> --reader "<quién>", y vuelve a comprobar. ' if cut else '')
                               + ('Las de sentences_without_study no tienen estudio detrás: si dicen algo de la literatura, márcalas o sácalas. ' if bare else '')
                               + 'Después muéstrale text y references tal cual, sin cambiar una cita, con file_link: ahí está de dónde sale cada oración. '
                               + ('Dile que lo de second_hand es de segunda mano y falta leer el original. ' if second_hand else '')
                               + ('Dile qué hay que completar a mano en incomplete_references; no lo completes de memoria. ' if gaps else '')
                               + 'Dile también que qué hizo cada estudio lo decidió un lector automático.'}
    return {'kind': 'paragraph', 'valid': False, 'problems': problems,
            'next_action': 'Corrige el borrador y vuelve a comprobarlo; no lo entregues así. No cambies un marker por otro para que pase: si ningún estudio lo dice, saca la oración.'}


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
    shown = {row['citation'] for held in rows for kind in ROLE for row in held.get(kind, [])}
    # A sentence rarely says what was studied; the title does.
    titles = {}
    for source in sources:
        if cite(source) in shown:
            titles.setdefault(cite(source), []).append(source.get('title'))
    return {'kind': 'draft_material', 'statements': rows, 'articles': {name: ' / '.join(held) for name, held in sorted(titles.items())}, 'use': {state: USE[state] for state in dict.fromkeys(row['state'] for row in rows)},
            **({'not_ready': waiting} if waiting else {}),
            'next_action': ('Las de not_ready tienen artículos sin leer: corre ez support antes de usarlas. ' if waiting else '') + HOW}
