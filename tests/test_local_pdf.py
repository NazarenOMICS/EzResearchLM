"""Offline tests use actual synthetic PDF extraction and no model/NotebookLM double."""
from contextlib import redirect_stdout
from io import StringIO
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from ez import cli, local_pdf, mcp_server
from ez.contracts import ContractError, digest
from ez.state import Store, atomic_json, lock, read_json
from local_pdf_fixture import fixture, QUOTE


class LocalPdfTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.folder, self.source = fixture(self.root)
        self.no_process = patch('ez.process.run', side_effect=AssertionError('No services allowed'))
        self.no_process.start()
        self.addCleanup(self.no_process.stop)

    def call(self, *args):
        output = StringIO()
        with redirect_stdout(output), patch('ez.cli.load_environment'), patch('ez.cli.load_user_config'):
            code = cli.main(['--root', str(self.root), *args, '--json'])
        return code, json.loads(output.getvalue())

    def read(self, *args, question='What changed in the blue counter?'):
        return self.call('pdf', question, '--project', 'synthetic', '--source', 's1', *args)

    def register(self, quote=QUOTE, page=2, text='The blue counter changed under the synthetic condition.'):
        return self.call('pdf-claim', text, '--project', 'synthetic', '--source', 's1', '--question', 'What changed?',
                         '--page', str(page), '--quote', quote)

    def test_end_to_end_without_notebook_answer_read_register_recover_and_check(self):
        self.assertFalse((self.folder / 'answer.json').exists())
        before = (self.folder / 'events.jsonl').read_bytes()
        code, reading = self.read('--pages', '2')
        self.assertEqual(code, 0)
        self.assertIn(QUOTE, reading['pages'][0]['text'])
        self.assertEqual(reading['source']['citation'], 'Example, 2026')
        self.assertEqual(reading['coverage']['complete_text_pages'], [2])
        self.assertFalse(reading['coverage']['whole_document_returned'])
        code, registered = self.register()
        self.assertEqual(code, 0, registered)
        proposal = registered['proposal']
        self.assertEqual(proposal['question'], 'What changed?')
        self.assertFalse(proposal['verification']['semantic_assessment'])
        code, recovered = self.call('pdf-claims', '--project', 'synthetic', '--claim', proposal['id'])
        self.assertEqual((code, recovered['proposal']), (0, proposal))
        code, listed = self.call('pdf-claims', '--project', 'synthetic')
        self.assertEqual(listed['proposals'][0]['id'], proposal['id'])
        draft = self.root / 'synthetic-draft.md'
        draft.write_text(proposal['text'] + ' (' + proposal['citation'] + ') ' + proposal['marker'], encoding='utf-8')
        code, checked = self.call('pdf-claims', '--project', 'synthetic', '--check', str(draft))
        self.assertEqual((code, checked['valid']), (0, True))
        self.assertIn('no evaluó', checked['must_tell'])
        self.assertEqual(before, (self.folder / 'events.jsonl').read_bytes())
        self.assertEqual(self.register()[1]['proposal']['id'], proposal['id'])

    def test_ambiguous_selection_foreign_missing_and_paths_do_not_read_arbitrary_files(self):
        fixture(self.root, source_id='s2', pages=['A different synthetic document.'], doi='10.0000/second')
        code, result = self.call('pdf', 'Question', '--project', 'synthetic')
        self.assertEqual((code, result['kind'], len(result['candidates'])), (0, 'pdf_selection', 2))
        fixture(self.root, project='foreign', source_id='foreign', pages=['Foreign project fixture.'])
        for selector in ('foreign', 'missing', self.source['pdf_path']):
            code, result = self.call('pdf', 'Question', '--project', 'synthetic', '--source', selector)
            self.assertEqual(result['kind'], 'pdf_selection')
            self.assertNotIn('pages', result)
        for selector in (self.source['doi'], self.source['content_sha256'][:12]):
            code, result = self.call('pdf', 'Question', '--project', 'synthetic', '--source', selector, '--pages', '2')
            self.assertEqual((code, result['kind']), (0, 'pdf_reading'))

    def test_duplicate_source_id_or_doi_with_different_bytes_is_ambiguous(self):
        fixture(self.root, pages=['Another actual synthetic PDF.'])
        self.assertEqual(self.read()[1]['kind'], 'pdf_selection')
        self.assertEqual(self.register()[0], 4)

    def test_missing_and_replaced_pdf_fail_at_read_registration_and_draft_check(self):
        marker = self.register()[1]['proposal']['marker']
        path = Path(self.source['pdf_path'])
        original = path.read_bytes()
        for contents in (None, b'changed'):
            if contents is None:
                path.unlink()
            else:
                path.write_bytes(contents)
            self.assertEqual(self.read()[0], 4)
            self.assertEqual(self.register()[0], 4)
            self.assertEqual(self.call('pdf-claims', '--project', 'synthetic', '--check-text', marker)[0], 4)
            index = self.call('pdf-claims', '--project', 'synthetic')[1]
            self.assertNotIn('text', index['proposals'][0])
            self.assertNotIn('must_tell', index)
            path.write_bytes(original)

    def test_manifest_contract_journal_and_registry_tampering_rejected(self):
        for name in ('sources.json', 'research-contract.json', 'events.jsonl'):
            with self.subTest(name=name):
                path = self.folder / name
                original = path.read_bytes()
                path.write_bytes(original.replace(b'Synthetic', b'Altered__', 1) if name != 'sources.json'
                                 else original.replace(b's1', b's2', 1))
                self.assertEqual(self.read()[0], 4)
                path.write_bytes(original)
        proposal = self.register()[1]['proposal']
        path = local_pdf.registry(self.root, 'synthetic') / 'claims.json'
        value = read_json(path)
        value[proposal['id']]['quote'] = 'Invented content with more than six different words.'
        atomic_json(path, value)
        self.assertEqual(self.call('pdf-claims', '--project', 'synthetic', '--claim', proposal['id'])[0], 4)

    def test_consistent_forged_source_or_contract_snapshot_cannot_replace_journal_state(self):
        for name, hash_key in (('sources.json', 'sources_hash'), ('research-contract.json', 'contract_hash')):
            with self.subTest(name=name):
                path = self.folder / name
                snapshot_path = self.folder / 'state-snapshot.json'
                original, original_snapshot = path.read_bytes(), snapshot_path.read_bytes()
                value = read_json(path)
                if name == 'sources.json':
                    value[0]['title'] = 'Forged synthetic metadata'
                else:
                    value['question'] = 'Forged synthetic contract question'
                atomic_json(path, value)
                snapshot = read_json(snapshot_path)
                snapshot['state'][hash_key] = digest(value)
                atomic_json(snapshot_path, snapshot)
                self.assertEqual(self.read('--pages', '2')[0], 4)
                self.assertEqual(self.register()[0], 4)
                path.write_bytes(original)
                snapshot_path.write_bytes(original_snapshot)

    def test_forged_snapshot_cannot_promote_unverified_identity(self):
        store = Store(self.folder)
        changed = dict(self.source, identity_status='unknown')
        state = store.state()
        state['sources_hash'] = digest([changed])
        with lock(self.folder):
            store.commit(state, {'sources.json': [changed]})
        atomic_json(self.folder / 'sources.json', [self.source])
        snapshot_path = self.folder / 'state-snapshot.json'
        snapshot = read_json(snapshot_path)
        snapshot['state']['sources_hash'] = digest([self.source])
        atomic_json(snapshot_path, snapshot)
        self.assertEqual(self.read('--pages', '2')[0], 4)

    def test_cache_text_never_legitimizes_invented_quote(self):
        cache = self.root.parent / 'cache' / 'pages' / (self.source['content_sha256'] + '.json')
        self.addCleanup(lambda: cache.unlink(missing_ok=True))
        fake = 'Invented passage absent from every page of this PDF.'
        atomic_json(cache, {'sha256': self.source['content_sha256'], 'pages': [fake] * 5})
        self.assertEqual(self.register(fake)[0], 4)
        self.assertNotIn(fake, self.read('--pages', '2')[1]['pages'][0]['text'])

    def test_literal_match_preserves_numbers_signs_punctuation_case_and_page(self):
        self.assertEqual(self.register(QUOTE.replace(' ', '\n'))[0], 0)
        for changed in (QUOTE.replace('-2', '2'), QUOTE.replace('+3', '-3'), QUOTE.replace('units.', 'units!'),
                        QUOTE.lower(), 'This invented quotation does not appear in the document.'):
            self.assertEqual(self.register(changed)[0], 4, changed)
        self.assertEqual(self.register(page=1)[0], 4)
        for page in (0, 6, -1):
            self.assertEqual(self.register(page=page)[0], 4)
        for pages in ('0', '6', '2-9', 'bad', '3-2'):
            self.assertEqual(self.read('--pages', pages)[0], 4)
        for quote, page in (('10 is a synthetic value with six words.', '-10 is a synthetic value with six words.'),
                            ('2.5 is a synthetic value with six words.', '12.5 is a synthetic value with six words.')):
            self.assertIsNone(local_pdf.literal(quote, page))

    def test_truncation_continues_without_losing_characters_and_never_marks_full_page(self):
        full = self.read('--pages', '2')[1]['pages'][0]['text']
        parts, offset = [], 0
        while True:
            code, result = self.read('--pages', '2', '--offset', str(offset), '--max-chars', '17')
            self.assertEqual(code, 0)
            row = result['pages'][0]
            self.assertTrue(row['truncated'])
            self.assertEqual(result['coverage']['complete_text_pages'], [])
            parts.append(row['text'])
            if row['next_offset'] is None:
                break
            offset = row['next_offset']
        self.assertEqual(''.join(parts), full)
        self.assertEqual(self.read('--pages', '2', '--offset', str(len(full) + 1))[0], 4)

    def test_lexical_ranking_and_empty_or_partial_reads_never_establish_absence(self):
        code, value = self.read(question='blue counter')
        self.assertEqual(value['pages'][0]['page'], 2)
        self.assertFalse(value['retrieval']['semantic_assessment'])
        code, value = self.read(question='unmatchablequestion')
        self.assertTrue(value['retrieval']['fallback_first_page'])
        self.assertFalse(value['coverage']['absence_assessed'])
        self.assertIn('no encontrado en lo consultado', value['must_do'])
        code, value = self.read('--pages', '5')
        self.assertTrue(value['pages'][0]['empty_text'])
        self.assertEqual(value['coverage']['complete_text_pages'], [])

    def test_the_question_can_be_searched_in_the_language_the_document_is_written_in(self):
        asked = '¿Qué cambió en el contador azul bajo la condición sintética?'
        code, blind = self.read(question=asked)
        self.assertEqual(code, 0)
        self.assertTrue(blind['retrieval']['fallback_first_page'])
        self.assertEqual(blind['retrieval']['terms_supplied'], [])
        code, guided = self.read('--terms', 'blue counter, synthetic condition', question=asked)
        self.assertEqual(code, 0)
        self.assertEqual(guided['pages'][0]['page'], 2)
        self.assertFalse(guided['retrieval']['fallback_first_page'])
        self.assertEqual(guided['retrieval']['terms_supplied'], ['blue counter', 'synthetic condition'])
        self.assertFalse(guided['retrieval']['semantic_assessment'])
        self.assertFalse(guided['coverage']['absence_assessed'])
        self.assertIn('--terms', blind['next_action'])

    def test_bibliography_rejected_and_other_work_attribution_preserved(self):
        quote = 'Example (2019). A fictional description of the green counter.'
        self.assertEqual(self.register(quote, 4)[0], 4)
        self.assertEqual(self.register('References\n' + quote, 4)[0], 4)
        quote = 'Another fictional report by Example (2019) described a green counter.'
        code, result = self.register(quote, 3, text='Another report described the green counter.')
        self.assertEqual(code, 0)
        self.assertEqual(result['proposal']['quote'], quote)
        self.assertIn('otro trabajo', result['must_tell'])

    def test_quote_overlapping_references_is_rejected_and_appendix_exits_references(self):
        before = 'The synthetic counter has a deliberately fictional context.'
        reference = 'Example (2019). A fictional description of the green counter.'
        appendix = 'Appendix\nThe synthetic appendix contains another entirely fictional description.'
        text = before + '\nReferences\n' + reference + '\n' + appendix
        fixture(self.root, source_id='overlap', pages=[text])
        for quote in (text, before + '\nReferences\n' + reference,
                      'References\n' + reference, reference + '\n' + appendix):
            code, _ = self.call('pdf-claim', 'Synthetic proposal.', '--project', 'synthetic', '--source', 'overlap',
                                '--question', 'What changed?', '--page', '1', '--quote', quote)
            self.assertEqual(code, 4, quote)
        code, _ = self.call('pdf-claim', 'Synthetic appendix proposal.', '--project', 'synthetic', '--source', 'overlap',
                            '--question', 'What changed?', '--page', '1', '--quote', appendix)
        self.assertEqual(code, 0)

    def test_old_canonical_bibliography_proposal_is_rejected_on_recovery_and_check(self):
        proposal_id = self.register()[1]['proposal']['id']
        entry = dict(local_pdf.load_claims(self.root, 'synthetic')[proposal_id])
        entry.update(page=4, quote='References\nExample (2019). A fictional description of the green counter.')
        entry.pop('id')
        entry['id'] = 'local-' + digest(entry)[:24]
        folder = local_pdf.registry(self.root, 'synthetic')
        with lock(folder):
            claims = {entry['id']: entry}
            Store(folder).commit({'claims': claims}, {'claims.json': claims})
        self.assertEqual(self.call('pdf-claims', '--project', 'synthetic', '--claim', entry['id'])[0], 4)
        self.assertEqual(self.call('pdf-claims', '--project', 'synthetic', '--check-text', f'[EZ:{entry["id"]}]')[0], 4)

    def test_proposal_cannot_resolve_in_another_project_or_via_forged_snapshot(self):
        proposal = self.register()[1]['proposal']
        code, result = self.call('pdf-claims', '--project', 'foreign', '--check-text', proposal['marker'])
        self.assertEqual((code, result['valid']), (4, False))
        path = local_pdf.registry(self.root, 'synthetic') / 'state-snapshot.json'
        snapshot = read_json(path)
        snapshot['state']['claims'] = {}
        atomic_json(path, snapshot)
        self.assertEqual(self.call('pdf-claims', '--project', 'synthetic', '--claim', proposal['id'])[0], 0)
        forged = dict(local_pdf.load_claims(self.root, 'synthetic')[proposal['id']], quote='Forged')
        with self.assertRaises(ContractError):
            local_pdf.validate_claim(self.root, 'synthetic', forged)

    def test_consistent_registry_rollback_still_hits_store_truncation_gate(self):
        self.register()
        folder = local_pdf.registry(self.root, 'synthetic')
        first_journal = (folder / 'events.jsonl').read_bytes()
        first_claims = (folder / 'claims.json').read_bytes()
        self.register(text='Another proposal concerning exactly the same synthetic condition.')
        (folder / 'events.jsonl').write_bytes(first_journal)
        (folder / 'claims.json').write_bytes(first_claims)
        self.assertEqual(self.call('pdf-claims', '--project', 'synthetic')[0], 4)

    def test_directed_reads_use_state_snapshot_without_full_projection_replay(self):
        store = Store(self.folder)
        state = store.state()
        state['synthetic_padding'] = 'x' * 150000
        with lock(self.folder):
            store.commit(state, {})
        with (self.folder / 'events.jsonl').open('ab') as stream:
            stream.write(b'{"incomplete":')
        with patch.object(Store, 'events', side_effect=AssertionError('Do not replay the full journal')):
            self.assertEqual(self.read('--pages', '2')[0], 0)

    def test_expand_context_preserves_arguments_as_data(self):
        question = 'What about "quoted" values, apostrophes\' and $(unsafe)?'
        project = 'synthetic project with spaces'
        fixture(self.root, project=project)
        code, result = self.call('pdf-claim', 'Synthetic proposal.', '--project', project, '--source', 's1',
                                 '--question', question, '--page', '2', '--quote', QUOTE)
        self.assertEqual(code, 0)
        self.assertEqual(result['proposal']['context']['expand'], {
            'command': 'pdf', 'question': question, 'project': project,
            'source': result['proposal']['sha256'], 'pages': '2'})

    def test_a_selected_source_does_not_pay_for_the_journal_of_a_run_that_does_not_hold_it(self):
        """Reading one PDF gated every run of the project: Store.state() hashes each whole journal."""
        other, _ = fixture(self.root, project='synthetic', source_id='s2', doi='10.0000/other')
        journal = other / 'events.jsonl'
        journal.write_bytes(journal.read_bytes().replace(b'Synthetic', b'Altered__', 1))
        code, value = self.read('--pages', '2')
        self.assertEqual(code, 0)
        self.assertEqual(value['source']['source_id'], 's1')
        # The run that does hold the selector is still gated, and so is a listing of the whole project.
        self.assertEqual(self.call('pdf', 'What changed?', '--project', 'synthetic', '--source', 's2',
                                   '--pages', '2')[0], 4)
        self.assertEqual(self.call('pdf', 'What changed?', '--project', 'synthetic')[0], 4)

    def test_registered_origin_check_does_not_read_unrelated_project_contract(self):
        proposal = self.register()[1]['proposal']
        other, _ = fixture(self.root, project='foreign', pages=['Foreign synthetic fixture.'])
        original = local_pdf.read_json
        def guarded(path):
            self.assertFalse(Path(path).is_relative_to(other))
            return original(path)
        with patch('ez.local_pdf.read_json', side_effect=guarded):
            self.assertEqual(self.call('pdf-claims', '--project', 'synthetic', '--claim', proposal['id'])[0], 0)

    def test_identity_gate_and_mcp_forwarding(self):
        with lock(self.folder):
            store = Store(self.folder)
            changed = dict(self.source, identity_status='unknown')
            state = store.state()
            state['sources_hash'] = digest([changed])
            store.commit(state, {'sources.json': [changed]})
        self.assertEqual(self.read()[1]['kind'], 'pdf_selection')
        with patch('ez.mcp_server.ez', return_value={}) as run:
            mcp_server.ez_pdf('Q', 'P', 's1', '2-3', 10, 4000)
            self.assertEqual(run.call_args.args, ('pdf', 'Q', '--project', 'P', '--source', 's1', '--pages', '2-3',
                                                 '--offset', 10, '--max-chars', 4000))
            mcp_server.ez_pdf_claim('T', 'P', 's1', 'Q', 2, QUOTE)
            self.assertIn('--question', run.call_args.args)
            mcp_server.ez_pdf_claims('P', check_text='Draft')
            self.assertEqual(run.call_args.args, ('pdf-claims', '--project', 'P', '--check-text', 'Draft'))
        self.assertTrue({mcp_server.ez_pdf, mcp_server.ez_pdf_claim, mcp_server.ez_pdf_claims} <= set(mcp_server.TOOLS))


if __name__ == '__main__':
    unittest.main()


class LocateGradesWithoutLooseningTheGateTests(unittest.TestCase):
    """Measured in the extraction pilot: of 950 citations, 19 matched as `literal` demands and 610 once the
    format was levelled. `literal` itself does not move: it is the gate of a claim."""
    PAGES = {1: 'Results. The synthetic blue coun-\nter changed from -2 to +3 units in this fixture.',
             2: 'Methods. Nothing of the result is repeated here, only the synthetic procedure.',
             3: 'Discussion. A different synthetic sentence about the green counter of the fixture.'}

    def test_the_levels_say_where_a_quote_is_and_which_ones_count_as_checked(self):
        quote = 'The synthetic blue counter changed from -2 to +3 units'
        self.assertEqual(local_pdf.locate(quote, self.PAGES, 1)['level'], 'format')
        found = local_pdf.locate(quote, self.PAGES, 2)
        self.assertEqual((found['level'], found['page']), ('another_page', 1))
        # Only the format is levelled: a dropped point or a changed case is not a format difference here.
        self.assertIn(local_pdf.locate('Methods Nothing of the result is repeated here', self.PAGES, 2)['level'],
                      ('words_only', None))
        self.assertIn(local_pdf.locate('methods. nothing of the result is repeated here', self.PAGES, 2)['level'],
                      ('words_only', None))

    def test_a_passage_that_begins_on_its_page_and_runs_into_the_next_is_cited_right(self):
        pages = {1: 'Results. The synthetic blue counter changed from -2 to',
                 2: '+3 units in this fixture, as its only table shows.', 3: 'Other text entirely.'}
        spanning = local_pdf.locate('The synthetic blue counter changed from -2 to +3 units in this fixture',
                                    pages, 1)
        self.assertEqual((spanning['level'], spanning['page'], spanning['continues_on']), ('spans_pages', 1, 2))
        # What sits wholly on the next page is not on the page that cited it.
        self.assertEqual(local_pdf.locate('+3 units in this fixture, as its only table shows.', pages, 1)['level'],
                         'another_page')

    def test_a_changed_digit_or_sign_is_never_levelled_into_a_match(self):
        for changed in ('The synthetic blue counter changed from 2 to +3 units',
                        'The synthetic blue counter changed from -2 to -3 units'):
            self.assertIn(local_pdf.locate(changed, self.PAGES, 1)['level'], ('words_only', None))
        self.assertIsNone(local_pdf.locate('Una frase que no está en ninguna página de este documento',
                                           self.PAGES, 1)['level'])

    def test_a_passage_crossing_the_page_is_found_even_where_the_spaces_were_dropped(self):
        pages = {1: 'Results.The synthetic blue counter changed from -2 to', 2: '+3units in this fixture.'}
        quote = 'The synthetic blue counter changed from -2 to +3 units in this fixture.'
        crossing = local_pdf.locate(quote, pages, 1)
        self.assertEqual((crossing['level'], crossing['continues_on']), ('spans_pages', 2))

    def test_a_space_that_is_missing_or_left_over_is_levelled_and_nothing_else_is(self):
        pages = {1: 'Results.The synthetic blue counter changed from -2 to +3units in this fixture.'}
        quote = 'The synthetic blue counter changed from -2 to +3 units in this fixture.'
        self.assertEqual(local_pdf.locate(quote, pages, 1)['level'], 'spacing')
        for changed in (quote.replace('-2', '2'), quote.replace('+3', '+4'), quote.replace('fixture.', 'fixture!'),
                        quote.lower()):
            self.assertIn(local_pdf.locate(changed, pages, 1)['level'], ('words_only', None), changed)


class APassageCutByTheHeadOfItsPageTests(unittest.TestCase):
    """Of the 1.380 citations that only matched by their words in the extraction of 2026-12-25, 829 held almost
    the whole passage on the page they cite, broken by a running head or a page number glued into the text."""

    def test_a_page_number_dropped_into_the_prose_still_counts_as_found_on_its_page(self):
        pages = {1: 'Chapter 3The synthetic blue counter changed from -2 to +3 units in this fixture.'}
        quote = 'The synthetic blue counter changed from -2 to +3 units in this fixture.'
        # A head at the very start is already a substring once the format is levelled.
        self.assertEqual(local_pdf.locate(quote, pages, 1)['level'], 'format')
        pages = {1: 'The synthetic blue counter changed 14 from -2 to +3 units in this fixture.'}
        found = local_pdf.locate(quote, pages, 1)
        self.assertEqual((found['level'], found['page'], found['pieces']), ('in_pieces', 1, 2))

    def test_a_figure_the_quote_lost_is_not_a_page_number(self):
        # Measured on the stored answers: «[1,2-14C]acetate» on the page and «[1,2-C]acetate» in the quote passed
        # as checked, with the lost «14» in the gap. A page number lands in prose, between two letters.
        self.assertIsNone(local_pdf.in_pieces('[1,2-C]acetate was added to the medium of this fixture',
                                              '[1,2-14C]acetate was added to the medium of this fixture'))
        self.assertIsNone(local_pdf.in_pieces('the reading of 1.55 111 units of the fixture',
                                              'the reading of 1.55 −111 units of the fixture'))

    def test_a_row_of_a_table_is_not_a_page_number(self):
        # Of the 23 gaps with digits that passed over the extraction of 2026-12-25, 22 were a plain whole number
        # and one was a row of a table, «1.55 −111», skipped by a quote that glued two rows and lost both values.
        page = 'starch, and sucrose metabolism 1.55 -111 cg0304 Putative membrane protein 1.36'
        quote = 'starch, and sucrose metabolismcg0304 Putative membrane protein 1.36'
        self.assertIsNone(local_pdf.in_pieces(quote, page))
        # A page's own number, bare or in brackets, is still the page's own.
        for number in ('156', '(2)'):
            held = 'starch, and sucrose metabolism ' + number + ' cg0304 Putative membrane protein'
            self.assertEqual(local_pdf.in_pieces('starch, and sucrose metabolismcg0304 Putative membrane protein',
                                                 held), 2, number)

    def test_a_word_the_quote_dropped_is_never_an_insert_of_the_page(self):
        # Measured on the stored answers of 2026-12-25: «did not increase» read as «did increase» passed as
        # checked, with «not» in the gap. A letter in the gap can reverse a finding, so no letter is allowed.
        page = 'The synthetic blue counter did not increase in the treated plates of this fixture.'
        self.assertIsNone(local_pdf.in_pieces('The synthetic blue counter did increase in the treated plates',
                                              page))
        self.assertIsNone(local_pdf.in_pieces('counter chan- Chapter 3 ged from', 'counter changed from'))

    def test_three_fragments_stitched_from_across_the_page_are_not_a_passage(self):
        page = ('The synthetic blue counter changed in this fixture. ' + 'Filler of the same page. ' * 6
                + 'from -2 to +3 units of the green counter.')
        quote = 'The synthetic blue counter changed from -2 to +3 units'
        self.assertIsNone(local_pdf.in_pieces(quote, page))
        self.assertIn(local_pdf.locate(quote, {1: page}, 1)['level'], ('words_only', None))

    def test_a_digit_a_sign_or_a_scrap_is_not_levelled_by_the_pieces_either(self):
        page = 'The synthetic blue counter changed 14 from -2 to +3 units in this fixture.'
        for changed in ('The synthetic blue counter changed from 2 to +3 units in this fixture.',
                        'The synthetic blue counter changed from -2 to +4 units in this fixture.',
                        'the synthetic blue counter changed from -2 to +3 units in this fixture.'):
            self.assertIsNone(local_pdf.in_pieces(changed, page), changed)
        # A cut never sits beside a digit or a sign, which is what would let a changed number pass as an
        # insert of the page: «from 2» against a page that says «from -2».
        self.assertIsNone(local_pdf.in_pieces('counter changed from 2 to +3 units of the fixture',
                                              'counter changed from -2 to +3 units of the fixture'))
        # A piece of a handful of characters is a coincidence, not a piece of the passage.
        self.assertIsNone(local_pdf.in_pieces('counter chan- ged from', 'counter chan' + 'x' * 30 + 'ged from'))


class NothingStitchedFromOnePagePassesAsItsPassageTests(unittest.TestCase):
    """`in_pieces` is the only rule that lets a passage be found with something between its parts, so it is the
    only door that could let a sentence assembled from a page pass as a quote of it. Swept here over hundreds of
    stitched quotes, because one example proves nothing about a rule meant to hold over thousands of citations."""

    def page(self, seed):
        import random
        maker = random.Random(seed)
        words = ['synthetic', 'counter', 'fixture', 'medium', 'replicate', 'culture', 'value', 'sample',
                 'control', 'treated', 'growth', 'assay', 'buffer', 'strain', 'reading', 'plate']
        return ' '.join(maker.choice(words) + maker.choice(['', '', '', ',', '.']) for _ in range(400))

    def test_two_fragments_from_far_apart_never_pass_however_the_page_reads(self):
        for seed in range(60):
            page = self.page(seed)
            words = page.split()
            for start in (0, 40, 120):
                head = ' '.join(words[start:start + 8])
                tail = ' '.join(words[start + 60:start + 68])  # far beyond any head or page number
                self.assertIsNone(local_pdf.in_pieces(head + ' ' + tail, page), (seed, start))

    def test_what_the_page_itself_holds_whole_is_found_whatever_the_rule_allows(self):
        for seed in range(60):
            page = self.page(seed)
            words = page.split()
            whole = ' '.join(words[30:46])
            self.assertEqual(local_pdf.in_pieces(whole, page), 1, seed)
            # The same passage with a running head dropped in the middle is the case this rule is for.
            cut = ' '.join(words[30:38]) + ' 14 ' + ' '.join(words[38:46])
            self.assertEqual(local_pdf.in_pieces(whole, cut), 2, seed)
            # A head that carries letters is refused, because a dropped word reads exactly the same way.
            self.assertIsNone(local_pdf.in_pieces(whole, ' '.join(words[30:38]) + ' Chapter 3 '
                                                  + ' '.join(words[38:46])), seed)


class FindingThePdfCostsOneStatAndNotTwoTests(unittest.TestCase):
    """Reading the 707 claims of the real corpus made 1.777 identity checks over 30 files, about 0,48 ms each
    on Windows, and half of that was a stat that `digest` makes again. The check itself is not cached away."""

    def test_a_directory_or_a_missing_file_is_still_not_taken_for_the_pdf(self):
        import tempfile
        from hashlib import sha256
        from pathlib import Path
        from ez.library import locate_pdf
        with tempfile.TemporaryDirectory() as temp:
            pdf = Path(temp) / 'x.pdf'
            pdf.write_bytes(b'%PDF-1.4 synthetic\n')
            digest = sha256(pdf.read_bytes()).hexdigest()
            self.assertEqual(locate_pdf({'content_sha256': digest, 'pdf_path': str(pdf)}), pdf)
            # Each case gets a hash of its own: a hash already resolved is remembered on purpose.
            self.assertIsNone(locate_pdf({'content_sha256': 'ab' * 32, 'pdf_path': str(Path(temp) / 'none.pdf')}))
            self.assertIsNone(locate_pdf({'content_sha256': 'cd' * 32, 'pdf_path': temp}))
            pdf.write_bytes(b'%PDF-1.4 another file with the same name\n')
            self.assertIsNone(locate_pdf({'content_sha256': 'ef' * 32, 'pdf_path': str(pdf)}))


class TheObligationNamesThePagesThatWereReadTests(unittest.TestCase):
    """El operador afirmó una ausencia sobre una obra de 83 páginas habiendo leído 3, y en otro turno dijo que
    había releído cada página pedida, que era falso (corrida del arnés, 2026-12-25). El dato ya estaba en
    `coverage`: lo que faltaba era que la obligación lo dijera con las páginas y el total adentro."""

    def test_reading_some_pages_says_which_and_how_many_are_left(self):
        from ez.local_pdf import pages_read
        said = pages_read([3, 4, 5], 83)
        self.assertIn('3 de las 83', said)
        self.assertIn('(3, 4, 5)', said)
        self.assertIn('80 páginas sin leer', said)
        self.assertIn('no digas ni des a entender que leíste más', said)

    def test_reading_the_whole_work_says_so_with_its_number(self):
        from ez.local_pdf import pages_read
        self.assertIn('las 12 páginas', pages_read(list(range(1, 13)), 12))

    def test_reading_no_whole_page_forbids_talking_about_the_work(self):
        from ez.local_pdf import pages_read
        self.assertIn('no digas nada sobre lo que dice o deja de decir', pages_read([], 83))


class APassageThatEndsOnThePageItCitesTests(unittest.TestCase):
    """Desde que la página citada es la del grueso del pasaje, el que cruza el corte llega con la página de
    llegada, no con la de salida: sin mirar atrás, 8 citas de Birch 2011 y Trötschel 2013 se quedaban sin
    comprobar aunque su texto esté entero entre las dos páginas (2026-12-25)."""

    PAGES = {1: 'Results. The culture was followed for twelve hours and each point is the mean of three',
             2: 'biological replicates measured by mass spectrometry in this fixture, as described above.',
             3: 'Discussion. Another sentence entirely of its own about the fixture.'}

    def test_it_is_checked_and_says_where_it_starts(self):
        quote = ('The culture was followed for twelve hours and each point is the mean of three biological '
                 'replicates measured by mass spectrometry')
        found = local_pdf.locate(quote, self.PAGES, 2)
        self.assertEqual((found['level'], found['page'], found['continues_on']), ('spans_pages', 1, 2))

    def test_a_passage_whole_on_the_page_before_is_not_a_crossing_one(self):
        # Entero en la página de antes es `another_page`: decir que cruza sería inventar un corte.
        found = local_pdf.locate('Results. The culture was followed for twelve hours', self.PAGES, 2)
        self.assertEqual(found['level'], 'another_page')
