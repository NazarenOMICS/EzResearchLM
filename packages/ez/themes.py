"""The map of a bibliography, from the articles' own words and without a model.

The subjects are the keywords the authors printed: nobody has to name them and none is made up. Each one is then
looked for in the body of every article, so one that printed no keywords still finds its place. It counts words:
an article that names a subject may not be about it, and the page says so.
"""
import re

KEYWORDS = re.compile(r'(?:^|\n)[^\S\n]*(?:key\s?words?(?: and phrases)?|palabras?[ -]clave|palavras[ -]chave)\b[^\S\n]*[:.—–-]?\s*', re.I)
KEYWORDS_END = re.compile(r'\n\s*(?:\d+\.?\s+)?(?:introduction|introducci[oó]n|introdu[cç][aã]o|background|abstract|resumen|'
                          r'citation|copyright|correspondence|received|©|\d+\s*\n)|\.\s*\n|\n\s*\n', re.I)
JUNK = re.compile(r'\d{3}|@|http|\bet al\b|\b\d+ of \d+\b|^vol(?:ume|\.)? ?\d', re.I)
# One loose word («classroom») is written in passing more often than a phrase, so it needs more mentions.
MENTIONS, WORD_MENTIONS, MAX_THEMES = 3, 10, 24
# A subject in most of the articles does not tell them apart: it goes in one line, not as a group.
COMMON = 0.6
# How a work says it was done, looked for only in its title and abstract, where a work speaks of itself.
DESIGNS = (('Revisión sistemática o metaanálisis', r'meta-?analy\w+|systematic review|revisi[oó]n sistem[aá]tica|metaan[aá]lisis'),
           ('Revisión', r'(?:this|present|current|state-of-the-art|narrative) (?:\w+ )?review|we review|review of|esta revisi[oó]n'),
           ('Experimento', r'experiments?\b|experimento|randomi[sz]ed|randomly assigned|aleatorizad\w+|(?:within|between)-subjects?'),
           ('Encuesta o cuestionario', r'surveys?\b|questionnaires?|encuestas?|cuestionarios?'),
           ('Entrevistas o cualitativo', r'interviews?\b|focus groups?|qualitative|entrevistas?|cualitativ\w+'),
           ('Neuroimagen', r'f?mri\b|\beeg\b|neuroimaging|brain imaging|neuroimagen'))


def printed_keywords(pages):
    text = '\n'.join(page or '' for page in pages[:2]).replace('\r', '')
    match = KEYWORDS.search(text)
    if not match:
        return []
    held = text[match.end():match.end() + 500]
    end = KEYWORDS_END.search(held)
    held = held[:end.start()] if end else held
    found = []
    for piece in re.split(r'[,;·•|]|\s{3,}', ' '.join(re.sub(r'-\n', '-', held).split())):
        piece = re.sub(r'^the\s+', '', piece.strip(' .:'), flags=re.I)
        if 3 <= len(piece) <= 45 and 1 <= len(piece.split()) <= 5 and not JUNK.search(piece):
            found.append(piece)
    return found if len(found) > 1 else []


INTRODUCTION = re.compile(r'\n\s*(?:\d+\.?\s+)?(?:introduction|introducci[oó]n|background)\s*\r?\n', re.I)


def abstract_end(pages, limit=700):
    """The last lines of the abstract, where a work says what it found itself: what comes before its keywords."""
    text = '\n'.join(page or '' for page in pages[:2]).replace('\r', '')
    match = KEYWORDS.search(text) or INTRODUCTION.search(text)
    return ' '.join(text[:match.start()].split())[-limit:] if match and 300 < match.start() < 6000 else None


def front(pages, limit=2600):
    """Title and abstract as printed, or the start of the first page when nothing says where they end."""
    text = '\n'.join(page or '' for page in pages[:2]).replace('\r', '')
    match = KEYWORDS.search(text) or INTRODUCTION.search(text)
    text = ' '.join(text[:match.start() if match and 300 < match.start() < 6000 else limit].split())
    # Title at one end and findings at the other: a long list of affiliations is what can go.
    return text if len(text) <= limit else text[:600] + ' […] ' + text[600 - limit:]


def key(text):
    """Plain words with the plural levelled, so «testing effects» and «testing effect» are one subject."""
    from .words import plain_words
    return ' '.join(w[:-1] if len(w) > 4 and w.endswith('s') and not w.endswith('ss') else w for w in plain_words(text))


def survey(pages_of):
    """{'themes': [{name, articles: {source_id: mentions}}], 'common', 'designs', 'without_theme'} of {source_id: pages}."""
    from .answers import body_pages
    names, bodies, designs = {}, {}, {}
    for source_id, pages in pages_of.items():
        for name in {key(name): name for name in printed_keywords(pages)}.items():
            names.setdefault(name[0], []).append(name[1])
        bodies[source_id] = ' ' + key('\n'.join(body_pages(pages).values())) + ' '
        text = '\n'.join(page or '' for page in pages[:2])
        front = INTRODUCTION.split(text, maxsplit=1)[0][:4500]
        for label, pattern in DESIGNS:
            if re.search(pattern, front, re.I):
                designs.setdefault(label, []).append(source_id)
    # In a large folder nearly every word is mentioned by many: what several authors chose as a keyword is a subject.
    chosen_by = 2 if len(bodies) >= 20 else 1
    found, common = {}, []
    for held, written in names.items():
        if len(held.replace(' ', '')) < 4 or len(written) < chosen_by:
            continue
        needed = MENTIONS if ' ' in held else WORD_MENTIONS
        articles = {source_id: count for source_id, body in bodies.items() if (count := body.count(f' {held} ')) >= needed}
        name = min(written, key=lambda n: (-written.count(n), n != n.lower(), n))
        name = name if re.search(r'\w[A-Z]', name) else name[0].lower() + name[1:]
        if len(bodies) >= 5 and len(articles) > COMMON * len(bodies):
            common.append((len(articles), name, held))
        elif len(articles) >= 2:
            found[held] = {'name': name, 'articles': articles, 'printed': len(written)}
    # «spacing effect» beside «spacing» is the same shelf twice: the form more authors chose stays.
    dropped = {held for held in found if held.endswith(' effect') and held[:-7] in {h for _, _, h in common}}
    for long in found:
        for short in (s for s in found if long.startswith(s + ' ')):
            less, more = sorted((short, long), key=lambda held: found[held]['printed'])
            shared = len(found[less]['articles'].keys() & found[more]['articles'].keys())
            if long == short + ' effect' or shared >= 0.8 * len(found[less]['articles']):
                dropped.add(less)
    themes = [theme for held, theme in found.items() if held not in dropped]
    themes = sorted(themes, key=lambda t: (-t['printed'], -len(t['articles'])))[:MAX_THEMES]
    themes.sort(key=lambda t: (-len(t['articles']), t['name'].lower()))
    placed = {source_id for theme in themes for source_id in theme['articles']}
    return {'themes': themes, 'common': [name for _, name, _ in sorted(common, key=lambda c: (-c[0], c[1]))],
            'designs': [{'name': label, 'articles': designs[label]} for label, _ in DESIGNS if label in designs],
            'without_theme': sorted(set(pages_of) - placed)}


# «(2006). Title of the work.», the form most reference lists print. Its title is then looked for in every list,
# so the ones written in another form count too.
LISTED = re.compile(r'\((?P<year>(?:19|20)\d{2})[a-z]?(?:,[^()]{3,20})?\)[.:,]?\s+(?P<title>[^()\[\]]{25,260}?)[.?!](?=\s)')
MAX_ABSENT = 12


def absent_works(references, own_titles, least=3):
    """The works several of these articles cite and none of them is: [{title, year, cited_by}], most cited first.

    references: {source_id: text of its reference list}. The title is copied as printed and nothing else is
    claimed about the work: who wrote it is not guessed.
    """
    from collections import Counter
    from .words import plain_words
    joined = {source_id: ''.join(plain_words(text)) for source_id, text in references.items()}
    own = [key for key in (''.join(plain_words(title)) for title in own_titles) if len(key) >= 25]
    written = {}
    for text in references.values():
        for match in LISTED.finditer(text.replace('\r', '')):
            title = ' '.join(re.sub(r'(?<=\w)[-\u2010]\s*\n\s*(?=[a-z])', '-', match['title']).split())
            held = ''.join(plain_words(title))
            if len(held) >= 25 and len(title.split()) >= 4 and not JUNK.search(title):
                written.setdefault(held, []).append((title, int(match['year'])))
    works = []
    for held, forms in written.items():
        # A title printed only once is in only one list unless another form of reference carries it: look anyway.
        times = {source_id: count for source_id, text in joined.items() if (count := text.count(held))}
        cited_by = sorted(times)
        if len(cited_by) < least or any(held.startswith(title) or title.startswith(held) for title in own):
            continue
        # A list names a work once and a journal many times.
        if sum(times.values()) > 1.5 * len(times):
            continue
        title, year = Counter(forms).most_common(1)[0][0]
        works.append({'title': title, 'year': year, 'cited_by': cited_by, 'key': held})
    works.sort(key=lambda w: (-len(w['cited_by']), len(w['key']), w['key']))
    kept = []
    for work in works:
        if not any(work['key'].startswith(k['key']) or k['key'].startswith(work['key']) for k in kept):
            kept.append(work)
    return [{k: v for k, v in work.items() if k != 'key'} for work in kept[:MAX_ABSENT]]
