"""Deliverables derived deterministically from answer.json: the evidence report and draft checks."""
import re

from .presenter import GAP_LABELS, REASON_LABELS, claim_citation, stated

STATUS = {'complete': 'Respuesta completa para el alcance acordado.',
          'partial': 'Respuesta parcial: algunas subpreguntas quedaron sin respaldo verificado.',
          'unavailable': 'Sin respuesta verificada todavía.'}
ROLE = {'qa': 'Pasaje citado por NotebookLM', 'verification': 'Pasaje citado en la verificación',
        'verification_quote': 'Cita textual de la verificación, encontrada en la fuente'}
METHOD = {'verified': '**Cómo se verificó:** cada afirmación proviene de una respuesta de NotebookLM sobre los PDFs del corpus y '
                      'pasó una segunda consulta de respaldo a NotebookLM. Es una verificación automática: no reemplaza la lectura '
                      'del pasaje en el PDF original.',
          'direct': '**Cómo se obtuvo:** cada afirmación es una oración de NotebookLM respondiendo sobre los PDFs del corpus, '
                    'con los pasajes que NotebookLM citó para ella. No pasó una segunda verificación por afirmación: lee el '
                    'pasaje antes de usarla en tu texto.'}
PER_SCOPE = 10
MARKER = re.compile(r'\[EZ:\s*([A-Za-z0-9_,/\s-]+)\]')


def bibliography(answer):
    """Sources in order of first citation; the key is the local source when known, else the remote ID."""
    order = {}
    for claim in answer.get('claims', []):
        for ref in claim.get('references', []):
            source = ref.get('source') or {}
            key = source.get('source_id') or ref['source_id']
            if key not in order:
                order[key] = (len(order) + 1, source, ref['source_id'])
    return order


def fingerprint(claim):
    """A short digest of what a claim says and what backs it, so a marker can be told apart from a renumbering.

    Ids are sequential per question, so a second run of the same corpus moved `qa2-23` to `qa2-8` and left
    `qa2-23` naming another claim: a marker already copied into a thesis pointed elsewhere (2026-12-08).
    """
    from hashlib import sha256
    import unicodedata
    text = unicodedata.normalize('NFKD', (claim.get('text') or '').casefold())
    body = ''.join(c for c in text if not unicodedata.combining(c))
    sources = sorted({(r.get('source') or {}).get('source_id') or r.get('source_id') or '' for r in claim.get('references', [])})
    return sha256(' '.join([' '.join(body.split()), *sources]).encode('utf-8')).hexdigest()[:12]


def verification_summary(answer, direct_total=None):
    """What the verification actually checked, in the shape the operator must repeat to the person.

    The data existed in answer.json and the person heard the opposite: in a live run the first
    automatic verification audited 8 of 120 claims, two came back without full support, and the
    operator presented one of them as confirmed and said nothing about the 112 left unchecked
    (2026-12-08). `must_tell` is that sentence, ready to be said before any synthesis.
    """
    verified = answer.get('audit_kind') == 'mechanical_traceability_and_notebooklm_support'
    # The text travels with it: naming only the marker sent the operator back to report.md to find out what it had to
    # say, and that round trip was 12,6 M cache tokens of a live run (2026-12-14).
    withheld = [{'id': c.get('id'), 'marker': c.get('marker'), 'reason': c.get('reason'),
                 'verdict': (c.get('verification') or {}).get('verdict'),
                 **({'text': c['text']} if c.get('text') else {}),
                 **({'context': ' '.join(str(c['context']).split())[:300]} if c.get('context') else {}),
                 **({'stated_verdict': (c.get('verification') or {}).get('stated_verdict')}
                    if (c.get('verification') or {}).get('stated_verdict') else {})}
                for c in answer.get('withheld_claims', [])]
    audited = len(answer.get('claims', [])) + len(withheld) if verified else 0
    total = direct_total if direct_total is not None else audited
    unchecked = max(0, total - audited)
    parts = []
    if not verified:
        parts.append('Ninguna afirmación pasó verificación automática: son citas de NotebookLM sin segunda consulta.')
    else:
        parts.append(f'Se verificaron {audited} afirmaciones' + (f' de {total}.' if total != audited else '.'))
    if withheld:
        # EZ was harsher in its prose than in its own data: a claim whose verdict is «partial» was told as one that
        # «no quedó respaldada», when the passage backs its core and not its whole scope (2026-12-13).
        name = lambda rows: ', '.join(w['marker'] or w['id'] or '?' for w in rows)
        partial = [w for w in withheld if w.get('stated_verdict') == 'partial' or w.get('reason') == 'verdict_partial']
        rest = [w for w in withheld if w not in partial]
        if rest:
            parts.append(f'{len(rest)} ' + ('no quedó respaldada y no se puede citar' if len(rest) == 1 else
                                            'no quedaron respaldadas y no se pueden citar') + f': {name(rest)}.')
        if partial:
            parts.append(f'{len(partial)} ' + ('quedó' if len(partial) == 1 else 'quedaron') +
                         f' con respaldo parcial: {name(partial)}. Dilo así, ni como confirmadas ni como refutadas, '
                         'y no las cites sin decir qué parte no está respaldada.')
    elif verified:
        parts.append('Ninguna de las verificadas quedó sin respaldo.')
    if unchecked:
        parts.append(f'Las {unchecked} restantes no se verificaron: no digas que lo están.')
    return {'mode': 'verified' if verified else 'direct', 'audited': audited, 'not_audited': unchecked,
            'supported': len(answer.get('claims', [])), 'withheld': withheld, 'must_tell': ' '.join(parts)}


def key_claims(answer, limit=8):
    """The claims backed by the most distinct sources, in delivery order on ties."""
    def sources(claim):
        return len({(r.get('source') or {}).get('source_id') or r['source_id'] for r in claim['references']})
    claims = answer.get('claims', [])
    ranked = sorted(range(len(claims)), key=lambda i: (-sources(claims[i]), i))[:limit]
    return [claims[i] for i in sorted(ranked)]


def entry(source, remote_id):
    if not source:
        return f'Fuente de NotebookLM {remote_id} (sin metadatos locales).'
    parts = [source.get('title') or source['source_id']]
    if source.get('authors'):
        from .presenter import author_list
        authors = ', '.join(author_list(source))
        parts.insert(0, authors)
    if source.get('year'):
        parts.append(f'({source["year"]})')
    if source.get('journal'):
        parts.append(source['journal'])
    ids = [f'{label} {source[key]}' for key, label in (('doi', 'DOI'), ('pmid', 'PMID'), ('pmcid', 'PMCID')) if source.get(key)]
    text = '. '.join(p.rstrip('.') for p in parts) + '.'
    if ids:
        text += ' ' + ' · '.join(ids) + '.'
    if source.get('pdf_path'):
        text += f' Archivo: `{source["pdf_path"]}` (SHA-256 `{source.get("content_sha256", "")}`).'
    if source.get('pdf_source'):
        text += f' Origen: {source["pdf_source"]}.'
    return text


def cited_as(claim):
    """« (García et al., 2021)» before the source numbers, or nothing when no source has authors."""
    citation = claim_citation(claim)
    return ' ' + citation if citation else ''


NEWS_WORDS = {'contradicts': 'halló lo contrario', 'no_effect': 'no halló ese efecto', 'cites_against': 'cita a otro que halló lo contrario', 'found': 'lo halló',
              'partly': 'lo halló en parte'}


def statement_lines(statements):
    """What can be affirmed, each thing with the studies behind it: the part of the report that goes into a thesis."""
    from .support import KIND_NAMES, STATES
    where = lambda row: row['citation'] + (f', p. {row["page"]}' if row.get('page') else '')
    lines = ['## Qué se puede afirmar, y con qué estudios', '',
             'Cada frase se cotejó con todos los artículos del proyecto que hablan de eso. La leyó un lector automático, no una persona: EZ '
             'comprobó que cada cita esté en su página.', '']
    for found in statements:
        lines += [f'### {found["text"]}', '', f'**{STATES[found["state"]]}**' + (f': {found["count"]}.' if found.get('count') else '.'), '']
        if found.get('by_study'):
            lines += ['Qué clase de estudios son: ' + '; '.join(f'{side}: {kinds}' for side, kinds in found['by_study'].items()) + '.' + (f' **{found["caution"]}**' if found.get('caution') else ''), '']
        for change in found.get('changes', []):
            came, again = ('; '.join(f'{where(row)} ({NEWS_WORDS.get(row["kind"], KIND_NAMES[row["kind"]])}' + (f'; antes: {row["before"]}' if row.get('before') else '') + ')'
                                     for row in change['articles'] if bool(row.get('before')) == read) for read in (False, True))
            who = ' '.join(filter(None, (came and f'Se sumó: {came}.', again and f'Se volvió a leer: {again}.', change.get('why'))))
            lines += [f'> **Cambió el {change["at"][:10]}.** ' + (f'Antes: «{STATES[change["was"]]}». ' if change['was'] != change['now'] else '')
                      + who, '']
        for kind, label in (('found', 'Lo halló'), ('contradicts', 'Halló lo contrario'), ('no_effect', 'No halló ese efecto'), ('partly', 'Lo halló en parte'), ('cites', 'Lo toma de otro trabajo'), ('cites_against', 'Cita a otro trabajo que halló lo contrario')):
            for row in found.get(kind, []):
                detail = row.get('reason') or row.get('who')
                lines.append(f'- {label}: {where(row)}' + (f' ({detail})' if detail else '') + f': «{row["quote"]}»' + (f' Es {row["study"]}.' if row.get('study') else '') + f' `{row["marker"]}`')
        if found.get('unsure'):
            lines.append('- Dudosos: ' + '; '.join(f'{row["citation"]} ({row["reason"]})' for row in found['unsure']) + '.')
        if found.get('mentions'):
            lines.append('- Hablan del tema y no lo dicen, no los cites para esto: ' + '; '.join(found['mentions']) + '.')
        lines.append('')
    return lines


def report_markdown(answer, contract, state, statements=()):
    sources = bibliography(answer)
    number = {key: n for key, (n, _, _) in sources.items()}
    lines = ['# Informe de evidencia', '',
             f'**Pregunta:** {contract["question"]["original"]}', '',
             f'**Estado:** {STATUS.get(answer["answer"]["status"], answer["answer"]["status"])}', '',
             METHOD.get(answer.get('delivery'), METHOD['verified']), '']
    if statements:
        lines += statement_lines(statements)
    if len(answer.get('claims', [])) > 8:
        lines += ['## Lo central', '', f'{len(answer["claims"])} afirmaciones en total; estas son las respaldadas por más fuentes.', '']
        for claim in key_claims(answer):
            cited = sorted({number[(r.get('source') or {}).get('source_id') or r['source_id']] for r in claim['references']})
            lines.append(f'- {stated(claim)}{cited_as(claim)} [{", ".join(map(str, cited))}] `[EZ:{claim["id"]}]`')
        lines.append('')
    lines += ['## Respuesta por subpregunta', '']
    gaps = {g['scope_id']: g for g in answer.get('gaps', [])}
    annex = []
    for scope in contract['scope']:
        lines += [f'### {scope["question"]}', '']
        claims = [c for c in answer.get('claims', []) if scope['id'] in c['scope_ids']]
        if len(claims) > PER_SCOPE:
            # Long answers show the best-supported claims here and keep the rest, complete, in an annex.
            shown = {c['id'] for c in key_claims({'claims': claims}, PER_SCOPE)}
            annex += [(scope, c) for c in claims if c['id'] not in shown]
            claims = [c for c in claims if c['id'] in shown]
        for claim in claims:
            cited = sorted({number[(r.get('source') or {}).get('source_id') or r['source_id']] for r in claim['references']})
            lines.append(f'- {stated(claim)}{cited_as(claim)} [{", ".join(map(str, cited))}] `[EZ:{claim["id"]}]`')
            for ref in claim['references']:
                key = (ref.get('source') or {}).get('source_id') or ref['source_id']
                warning = ' (no se encontró literal en el texto indexado; revísalo en el PDF)' if ref.get('found_in_fulltext') is False else ''
                page = f', p. {ref["page"]}' if ref.get('page') else ''
                lines.append(f'  - {ROLE.get(ref.get("role", "qa"), "Pasaje")} [{number[key]}{page}]{warning}: «{ref["cited_text"]}»')
            for item in claim.get('warnings', []):
                if item['code'] == 'numbers_not_in_passages':
                    lines.append(f'  - Aviso: los números {", ".join(item["values"])} no aparecen en los pasajes citados; verifícalos en el PDF.')
            if claim.get('human_check'):
                judgement = {'supported': 'respaldada', 'partial': 'respaldo parcial'}.get(claim['human_check']['judgement'],
                                                                                           claim['human_check']['judgement'])
                lines.append(f'  - Revisión humana: {judgement}.')
        hidden = sum(1 for item in annex if item[0] is scope)
        if hidden:
            lines.append(f'- Otras {hidden} afirmaciones de esta subpregunta están en el anexo.')
        if not claims:
            lines.append('- Sin afirmaciones verificadas.')
        if scope['id'] in gaps:
            for cause in gaps[scope['id']]['causes']:
                detail = f' ({cause["title"]})' if cause.get('title') else ''
                lines.append(f'- Pendiente: {GAP_LABELS.get(cause["cause"], cause["cause"])}{detail}.')
        lines.append('')
    if answer.get('changes'):
        changes = answer['changes']
        lines += ['## Cambios respecto de la versión anterior', '',
                  f'Versión anterior: `{changes.get("previous_run")}`. Afirmaciones nuevas: {len(changes["new"])}; '
                  f'se mantienen: {len(changes["kept"])}; ya no se sostienen: {len(changes["dropped"])}.', '']
        lines += [f'- Ya no se sostiene: {c["text"]}' for c in changes['dropped']]
        lines += [f'- Fuente nueva: {title}' for title in changes.get('new_sources', [])]
        lines.append('')
    if answer.get('withheld_claims'):
        lines += ['## Qué no se pudo afirmar', '']
        lines += [f'- {c["text"]} — {REASON_LABELS.get(c["reason"], c["reason"])}.' for c in answer['withheld_claims']]
        lines.append('')
    if answer.get('uncited_statements'):
        lines += ['## Lo que NotebookLM dijo sin citar', '',
                  'No es evidencia: NotebookLM no citó pasajes para estas oraciones. Suelen señalar límites del corpus.', '']
        lines += [f'- {n["question_id"]}: {n["text"]}' for n in answer['uncited_statements']]
        lines.append('')
    if answer.get('review_adjustments'):
        lines += ['## Correcciones automáticas de la revisión', '']
        for item in answer['review_adjustments']:
            target = item.get('claim_id') or item.get('scope_id')
            lines.append(f'- {target}: `{item["field"]}` pasó de {item["from"]} a {item["to"]}.')
        lines.append('')
    if answer.get('skipped_questions'):
        lines += ['## Preguntas que no se consultaron', '']
        lines += [f'- {q["question_id"]}: {REASON_LABELS.get(q["reason"], q["reason"])}.' for q in answer['skipped_questions']]
        lines.append('')
    lines += ['## Fuentes citadas', '']
    lines += [f'{n}. {entry(source, remote)}' for _, (n, source, remote) in sorted(sources.items(), key=lambda item: item[1][0])]
    if not sources:
        lines.append('Ninguna.')
    lines.append('')
    if answer.get('corpus_exclusions') or state.get('discovery_failures'):
        lines += ['## Fuentes que no entraron al corpus', '']
        for source in answer.get('corpus_exclusions', []):
            detail = f' ({source["detail"]})' if source.get('detail') else ''
            routes = ', '.join(f'{r["provider"]} ({r["failure_code"]})' for r in source.get('routes', []))
            routes = f' Rutas probadas: {routes}.' if routes else ''
            lines.append(f'- {source.get("title") or source["source_id"]}: {REASON_LABELS.get(source["reason"], source["reason"])}{detail}.{routes}')
        for failure in state.get('discovery_failures', []):
            lines.append(f'- Búsqueda {failure.get("query_id")} en {failure.get("provider")}: no se completó ({failure.get("reason")}).')
        lines.append('')
    if annex:
        lines += ['## Anexo: resto de las afirmaciones', '']
        for scope, claim in annex:
            cited = sorted({number[(r.get('source') or {}).get('source_id') or r['source_id']] for r in claim['references']})
            lines.append(f'- ({scope["id"]}) {stated(claim)}{cited_as(claim)} [{", ".join(map(str, cited))}] `[EZ:{claim["id"]}]`')
            for ref in claim['references']:
                key = (ref.get('source') or {}).get('source_id') or ref['source_id']
                page = f', p. {ref["page"]}' if ref.get('page') else ''
                lines.append(f'  - {ROLE.get(ref.get("role", "qa"), "Pasaje")} [{number[key]}{page}]: «{ref["cited_text"]}»')
        lines.append('')
    lines += ['## Trazabilidad', '',
              f'- Corrida: `{state["run_id"]}`',
              f'- Contrato: `{answer["contract_hash"]}`',
              f'- Corpus: `{answer["corpus_hash"]}`',
              f'- Revisión: `{answer.get("review_hash") or "sin revisión (entrega directa)"}`',
              f'- Protocolo de verificación: `{answer.get("support_protocol")}`',
              '- Para redactar con estas afirmaciones, cita cada una con su marcador `[EZ:<id>]` y comprueba el borrador con '
              '`ez draft <corrida> --check <archivo>`.', '']
    return '\n'.join(lines)


def check_draft(answer, text, other_run=None, pdf_page=None, previous=None, local_claim=None):
    """Every marker must name a delivered claim; sentences without a marker are listed for review.

    [EZ:<id>] names a claim of this run; [EZ:<run_id>/<id>] a claim of another research of the
    project, found by ez recall or ez ask. other_run(run_id) returns that run's answer or None.
    [EZ:pdf-<sha12>-p<page>] names a literal passage of a verified project PDF found by ez recall;
    pdf_page(sha12, page) says whether that PDF and page exist. previous maps claim id to fingerprint in
    an earlier delivery of the same run (the direct one a verification replaced): a marker whose id is in
    both with another fingerprint names other content than it did when it was copied.
    """
    def claims_of(value):
        return {c['id'] for c in value.get('claims', [])}, {c['id'] for c in value.get('withheld_claims', [])}
    delivered, withheld = claims_of(answer)
    used, unknown, refused, others = set(), set(), set(), {}
    for group in MARKER.findall(text):
        for claim_id in (x.strip() for x in group.split(',') if x.strip()):
            used.add(claim_id)
            if re.fullmatch(r'local-[0-9a-f]{24}', claim_id):
                if not (local_claim and local_claim(claim_id)):
                    unknown.add(claim_id)
                continue
            page_ref = re.fullmatch(r'pdf-([0-9a-f]{12})-p(\d+)', claim_id)
            if page_ref:
                if not (pdf_page and pdf_page(page_ref[1], int(page_ref[2]))):
                    unknown.add(claim_id)
                continue
            run_id, _, local = claim_id.rpartition('/')
            if run_id:
                if run_id not in others:
                    other = other_run(run_id) if other_run else None
                    others[run_id] = claims_of(other) if other else (set(), set())
                known, held = others[run_id]
            else:
                known, held = delivered, withheld
            if local in held:
                refused.add(claim_id)
            elif local not in known:
                unknown.add(claim_id)
    current = {c['id']: c.get('fingerprint') or fingerprint(c) for c in answer.get('claims', [])}
    moved = sorted(claim_id for claim_id in used
                   if claim_id in current and (previous or {}).get(claim_id)
                   and previous[claim_id] != current[claim_id])
    unmarked = []
    for line in text.splitlines():
        if not line.strip() or line.lstrip().startswith(('#', '>', '|', '```')):
            continue
        for sentence in re.split(r'(?<=[.!?])\s+', line.strip()):
            plain = MARKER.sub('', sentence).strip()
            if len(plain) >= 40 and not MARKER.search(sentence):
                unmarked.append(plain)
    return {'kind': 'draft_check', 'valid': not unknown and not refused and not moved,
            'claims_used': sorted(used - unknown - refused - set(moved)),
            'unknown_markers': sorted(unknown), 'withheld_markers': sorted(refused), 'moved_markers': moved,
            'unmarked_sentences': unmarked[:50], 'unmarked_count': len(unmarked),
            'next_action': ('Los marcadores son válidos; esto no verifica el significado ni el respaldo de las frases. '
                            'Revisa el estado de verificación, el alcance y las oraciones sin marcador.')
            if not unknown and not refused and not moved else
            ('Estos marcadores ya no nombran lo que nombraban cuando se copiaron, porque la corrida los renumeró: '
             + ', '.join(moved) + '. Busca cada afirmación por su texto y corrige el marcador antes de entregar. '
             if moved else '')
            + ('El borrador cita afirmaciones inexistentes o retenidas. Corrígelo antes de entregarlo.'
               if unknown or refused else '').strip()}


def citation_key(source, used):
    """surnameYEAR, with a, b, c… when two works share it."""
    import unicodedata
    from .presenter import author_list, surname as surname_of
    # The first author, also when the index joined every author in one string with «;»: taking the last word of that
    # string named notes and BibTeX keys after the last author (a live run, 2026-10-11).
    authors = source.get('authors')
    if isinstance(authors, list):
        first_author = authors[0] if authors else None
    else:
        authors = author_list(source)
        first_author = authors[0] if authors else None
    surname = surname_of(first_author).replace(' ', '') if first_author else ''
    surname = unicodedata.normalize('NFKD', surname.replace('ß', 'ss')).encode('ascii', 'ignore').decode()
    key = (re.sub(r'[^A-Za-z]', '', surname).lower() or 'fuente') + str(source.get('year') or '')
    candidate, suffix = key, 0
    while candidate in used:
        candidate = key + 'abcdefghijklmnopqrstuvwxyz'[suffix % 26]
        suffix += 1
    used.add(candidate)
    return candidate


def export_bibliography(sources, kind='bibtex'):
    """BibTeX or RIS for reference managers, from the sources' recorded metadata only."""
    used, chunks = set(), []
    for source in sources:
        from .presenter import author_list
        authors = author_list(source)
        if kind == 'ris':
            lines = ['TY  - JOUR', f'TI  - {source.get("title", "")}']
            lines += [f'AU  - {a}' for a in authors if a]
            for tag, field in (('PY', 'year'), ('JO', 'journal'), ('VL', 'volume'), ('IS', 'issue'), ('SP', 'pages'), ('DO', 'doi')):
                if source.get(field):
                    lines.append(f'{tag}  - {source[field]}')
            if source.get('url') and not source.get('doi'):
                lines.append(f'UR  - {source["url"]}')
            if source.get('pmid'):
                lines.append(f'AN  - PMID:{source["pmid"]}')
            chunks.append('\n'.join(lines + ['ER  - ']))
            continue
        raw_authors = source.get('authors')
        if isinstance(raw_authors, list) and len(raw_authors) == len(authors):
            authors = [('{'+str(author.get('literal'))+'}') if isinstance(author, dict) and author.get('literal')
                       else display for author, display in zip(raw_authors, authors)]
        fields = [('title', '{' + str(source.get('title', '')) + '}'), ('author', ' and '.join(a for a in authors if a)),
                  ('year', source.get('year')), ('journal', source.get('journal')), ('volume', source.get('volume')),
                  ('number', source.get('issue')), ('pages', source.get('pages') or source.get('article_number')), ('doi', source.get('doi')),
                  ('pmid', source.get('pmid')), ('url', None if source.get('doi') else source.get('url'))]
        body = ',\n'.join(f'  {name} = {{{value}}}' if name != 'title' else f'  title = {value}' for name, value in fields if value)
        chunks.append(f'@article{{{citation_key(source, used)},\n{body}\n}}')
    return '\n\n'.join(chunks) + '\n'
