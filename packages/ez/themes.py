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


def front(pages, limit=2600):
    """Title and abstract as printed, or the start of the first page when nothing says where they end."""
    text = '\n'.join(page or '' for page in pages[:2]).replace('\r', '')
    match = KEYWORDS.search(text) or INTRODUCTION.search(text)
    text = ' '.join(text[:match.start() if match and 300 < match.start() < 6000 else limit].split())
    # Title at one end and findings at the other: a long list of affiliations is what can go.
    return text if len(text) <= limit else text[:600] + ' […] ' + text[600 - limit:]


def abstract(pages, limit=1100):
    """What the article says it did, from its own abstract; its first page when no heading says where that is."""
    text = '\n'.join(page or '' for page in pages[:2]).replace('\r', '')
    start = re.search(r'\b(?:abstract|a b s t r a c t|resumen)\b[\s:.—-]*', text, re.I)
    if not start or start.end() > 6000:
        return front(pages, limit)
    end = KEYWORDS.search(text, start.end()) or INTRODUCTION.search(text, start.end())
    return ' '.join(text[start.end():end.start() if end and end.start() - start.end() > 200 else start.end() + limit * 2].split())[:limit]


def opening(source, pages, limit=1500):
    """The title and the abstract: what a reader needs to know what kind of study it was. The start of the page, cut to size, spent itself on the
    affiliations and dropped «we conducted a preregistered controlled experiment», so nobody could object that it was called longitudinal (2026-12-28)."""
    return ' '.join(f'{source.get("title") or ""}. {abstract(pages, limit)}'.split()).lstrip('. ')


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
# Where a title may start and end in a reference, whatever the style: after «(2011). », after the authors' last initial or
# inside quotation marks, and up to a full stop, a question or the closing quote.
PIECE = re.compile(r'(?:^|(?<=[.!]\s)|(?<=[A-Z]:\s)|(?<=["“”«]))(?![A-Z]{1,3}[.,] )(?=(?P<title>[^\W\d_][^"“”«»]{23,260}?)(?:[.?!](?:\s|["”]|$)|,?["”»]))', re.S)
YEAR = re.compile(r'(?:19|20)\d{2}')
NOT_A_TITLE = re.compile(r'^[Ii]n: |^[^\W\d_][\w\u2019\'-]+ [A-Z]{1,3}[.,:] |[Cc]onflicts? of [Ii]nterest|[Cc]opyright|[Cc]reative [Cc]ommons|\. J |\b[Ee]ditors?\b|\b[Ee]ds?\b|\d+ ?\(\d|, \d+, |\d[-\u2013]\d+$|, \d+$')
# «for 354 diseases», «the 2007 manual», «1990-2017: a»: a number inside a title, not the pages of a journal.
COUNT = re.compile(r'(?<![\d(,\u2013-])(?:\d{3}|(?:19|20)\d{2}(?:[-\u2013](?:19|20)\d{2})?)(?=[:,]? [^\W\d]|$)')
CHAPTER = re.compile(r'^Chapter \w+\s*[-\u2010-\u2015.:]\s*', re.I)
JOINING = set('a an the of in on for to with from by as is are do does how what when why de del la el los las en para con que un una'.split())
MAX_ABSENT = 12


def letters(text):
    """(text without spaces, marks or accents; position of each of its characters in the original)."""
    import unicodedata
    held, places = [], []
    for place, character in enumerate(text):
        for plain in unicodedata.normalize('NFKD', character).casefold():
            if plain.isalnum() and plain.isascii():
                held.append(plain)
                places.append(place)
    return ''.join(held), places


def is_title(text):
    """Not a list of authors, a journal, a publisher or a web address."""
    words = text.split()
    initials = sum(bool(re.fullmatch(r'(?:[A-Z]\.?-?){1,3},?;?', word)) for word in words)
    if len(words) < 4 or initials > 1 or JUNK.search(COUNT.sub('', text)) or NOT_A_TITLE.search(text) or sum(len(w) >= 4 for w in words) < 3:
        return False
    # «Policy Insights Behav Brain Sci», «Nathan, and Daniel T. Willingham»: only names, with nothing that joins them.
    return any(w in JOINING for w in text.casefold().split()) or sum(w[0].isupper() for w in words) < 0.6 * len(words)


def year_near(text, start, end):
    """The year of the reference whose title is there: just before it, as in «(2011). », or the first one after it."""
    before = YEAR.findall(text[max(0, start - 14):start])
    if before:
        return int(before[-1])
    after = YEAR.search(text[end:end + 170])
    return int(after[0]) if after else None


def absent_works(references, own_titles, least=3, fronts=()):
    """The works several of these articles cite and none of them is: [{title, year, cited_by}], most cited first.

    references: {source_id: text of its reference list}, in any style. fronts: the start of each article's first page,
    because one without a confirmed record is in the folder under the name of its file. The title is copied as
    printed and nothing else is claimed about the work: who wrote it is not guessed.
    """
    from collections import Counter, defaultdict
    from difflib import SequenceMatcher
    size = 18
    read = {source_id: (text, *letters(text)) for source_id, text in references.items()}
    # Only what starts like something in several lists can be a work several of them cite.
    starts = defaultdict(set)
    for source_id, (text, held, places) in read.items():
        for n in range(len(places)):
            if n == 0 or places[n] - places[n - 1] > 1:
                starts[held[n:n + size]].add(source_id)
    own = [key for key in (letters(title or '')[0] for title in own_titles) if len(key) >= 25]
    fronts = [letters(front)[0] for front in fronts]
    written = defaultdict(Counter)
    for text in references.values():
        for match in PIECE.finditer(text):
            title = ' '.join(CHAPTER.sub('', re.sub(r'(?<=\w)[-\u2010]\s*\n\s*(?=[a-z])', '-', match['title'])).split())
            held = letters(title)[0]
            if len(held) >= 25 and len(starts[held[:size]]) >= least and is_title(title):
                written[held][title] += 1
    works = []
    for held, forms in written.items():
        years, times, second = {}, 0, 0
        for source_id in starts[held[:size]]:
            text, joined, places = read[source_id]
            for at in (m.start() for m in re.finditer(held, joined)):
                start, end = places[at], places[at + len(held) - 1] + 1
                before = text[max(0, start - 250):start].strip()
                # Followed or preceded by more words, it is a piece of the title of another work.
                if before[-1:].islower() or text[end:end + 9].strip()[:1].isalpha():
                    continue
                times += 1
                if source_id not in years:
                    years[source_id] = year_near(text, start, end)
                    second += is_title(re.split(r'[.?!]\s', before.rstrip('.?!'))[-1])
        # A list names a work once and a journal many times, and a journal comes with a different year each time.
        # A piece that follows half a title in most lists is its other half, and the first one already names the work.
        if len(years) < least or times > 1.5 * len(years) or second > len(years) / 2:
            continue
        year, same = Counter(years.values()).most_common(1)[0]
        if year is None or same < 0.6 * len(years):
            continue
        # Rather leave out a work than call missing one that is there, so a front that only mentions it is enough.
        if any(held.startswith(title) or title.startswith(held) for title in own) or any(held in front for front in fronts):
            continue
        works.append({'title': forms.most_common(1)[0][0], 'year': year, 'cited_by': set(years), 'key': held})
    works.sort(key=lambda w: (-len(w['cited_by']), len(w['key']), w['key']))
    kept = []
    for work in works:
        # The same work with and without its subtitle, or with «practise» for «practice».
        headed = re.match(r'[^.,;:]{3,60}: ', work['title'])
        same = next((k for k in kept if work['key'].startswith(k['key']) or k['key'].startswith(work['key'])
                     or k['year'] == work['year'] and (work['key'] in k['key'] or k['key'] in work['key'])
                     or work['key'][:8] == k['key'][:8]
                     and SequenceMatcher(None, work['key'], k['key'], autojunk=False).ratio() > 0.9), None)
        if same:
            same['cited_by'] |= work['cited_by']
            if headed and work['key'] != same['key'] and work['key'].endswith(same['key']):
                # What was found first is only its subtitle.
                same['title'], same['key'] = work['title'], work['key']
        elif len(kept) < 3 * MAX_ABSENT:
            kept.append(work)
    kept.sort(key=lambda w: (-len(w['cited_by']), w['key']))
    return [{'title': w['title'], 'year': w['year'], 'cited_by': sorted(w['cited_by'])} for w in kept[:MAX_ABSENT]]
