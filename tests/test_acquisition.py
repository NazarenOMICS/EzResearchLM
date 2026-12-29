import io
from pathlib import Path
import tarfile
import tempfile
import time
import unittest
from unittest.mock import patch

from pypdf import PdfWriter

from ez.acquisition import Retriever, archive_pdf
from ez.acquisition import verify_identity
from ez.contracts import draft, validate
from ez.contracts import ContractError


class Response:
    def __init__(self, status=200, data=b'', headers=None):
        self.status_code, self.data, self.headers = status, data, headers or {}
        self.closed = False

    def iter_content(self, size):
        yield self.data

    def close(self):
        self.closed = True


class Session:
    def __init__(self, responses):
        self.headers = {}
        self.responses = iter(responses)
        self.calls = []

    def get(self, url, **kwargs):
        self.calls.append((url, kwargs))
        return next(self.responses)


class AcquisitionTests(unittest.TestCase):
    def test_addendum_citing_original_doi_is_not_the_original_paper(self):
        source = {'title': 'The FAIR Guiding Principles for scientific data management and stewardship', 'doi': '10.1038/sdata.2016.18'}
        header = 'https://doi.org/10.1038/s41597-019-0009-6\nAddendum: ' + source['title'] + '\nAddendum to: https://doi.org/' + source['doi']
        with patch('ez.pdftext.header', side_effect=lambda *_: (header, {})):
            self.assertEqual(verify_identity('synthetic.pdf', source), 'needs_review')
            # Conflicting document identifiers remain ambiguous without a notice label.
            header = header.replace('Addendum', 'Related paper')
            self.assertEqual(verify_identity('synthetic.pdf', source), 'needs_review')

    def test_identity_accepts_font_ligatures_but_not_an_unrelated_title(self):
        header = ('A scienti ﬁc data example\nAuthors and text', {'Subject': 'doi:10.1234/example'})
        with patch('ez.pdftext.header', return_value=header):
            self.assertEqual(verify_identity('synthetic.pdf', {'title': 'A scientific data example', 'doi': '10.1234/example'}), 'verified')
            self.assertEqual(verify_identity('synthetic.pdf', {'title': 'An unrelated paper title', 'doi': '10.1234/example'}), 'needs_review')
            self.assertEqual(verify_identity('synthetic.pdf', {'title': 'A scientific data example', 'doi': '10.1234/other'}), 'needs_review')

    def test_a_doi_broken_across_lines_or_closing_a_sentence_still_identifies_the_work(self):
        source = {'title': 'A selective block of apical growth in model bacteria', 'doi': '10.1128/mbio.02213-16'}
        printed = source['title'] + '\nCitation: mBio 8:e02213-16. https://doi.org/10.1128/\r\nmBio.02213-16.\r\nEditor'
        with patch('ez.pdftext.header', return_value=(printed, {})):
            self.assertEqual(verify_identity('synthetic.pdf', source), 'verified')
        # A longer DOI that merely starts with this one is another work.
        longer = source['title'] + '\nhttps://doi.org/10.1128/mbio.02213-16.s001'
        with patch('ez.pdftext.header', return_value=(longer, {})):
            self.assertEqual(verify_identity('synthetic.pdf', source), 'needs_review')

    def test_a_working_paper_registered_on_its_own_is_the_last_route(self):
        record = {'source_id': 's1', 'doi': '10.0000/journal.1', 'title': 'Slow counters and warm rooms: evidence from imaginary towns',
                  'authors': [{'family': 'Pérez'}, {'family': 'Li'}]}

        def work(title, people, url, kind='preprint', doi=None):
            return {'title': title, 'type': kind, 'doi': doi, 'authorships': [{'author': {'display_name': name}} for name in people],
                    'locations': [{'is_oa': True, 'pdf_url': url, 'version': 'submittedVersion'}]}
        both, title = ['Ana Pérez', 'Wei Li'], 'Slow Counters & Warm Rooms: Evidence from Imaginary Towns'
        answer = {'results': [work(title, ['Ana Pérez', 'Another Li', 'Third One'], 'https://a.example/1.pdf'), work('Warm rooms, revisited', both, 'https://a.example/2.pdf'),
                              work(title, both, 'https://a.example/3.pdf', 'dataset'), work(title, both, 'https://doi.org/10.0000/same'),
                              work(title, both, 'https://a.example/4.pdf', doi='https://doi.org/10.0000/journal.1'), work(title, both, 'https://series.example/paper.pdf')]}
        with tempfile.TemporaryDirectory() as folder:
            retriever = Retriever(folder, 's1', session=Session([]))
            with patch.object(retriever, 'locations', return_value=[]), patch.object(retriever, 'metadata', return_value=answer) as asked, \
                    patch.object(retriever, 'request', return_value=(None, None)) as requested:
                self.assertEqual(retriever.acquire(record)['acquisition_status'], 'manual_needed')
            self.assertEqual([call.args[0] for call in requested.call_args_list], ['https://series.example/paper.pdf'])
            self.assertEqual(asked.call_count, 1)
            self.assertEqual(retriever.location_metadata['https://series.example/paper.pdf']['other_version'], title)
            # Two words are the title of too many things.
            with patch.object(retriever, 'metadata') as asked:
                self.assertEqual(retriever.other_versions(dict(record, title='Slow counters')), [])
            asked.assert_not_called()

    def test_anna_archive_is_not_reachable_from_contracts_or_records(self):
        contract = draft('Pregunta', {})
        contract['acquisition'].update(anna_enabled=True, consent_id='legacy')
        with self.assertRaises(ContractError):
            validate(contract)
        with tempfile.TemporaryDirectory() as folder:
            source = {'source_id': 's1', 'doi': '10.1234/example',
                      'anna_consent': {'url': 'https://annas-archive.org/md5/' + 'b' * 32}}
            session = Session([Response(404)])
            retriever = Retriever(folder, 's1', session=session, check_url=lambda u: None)
            result = retriever.acquire(source, candidates=[('https://repository.example/paper.pdf', 'direct')])
            self.assertEqual(result['acquisition_status'], 'manual_needed')
            self.assertEqual([url for url, _ in session.calls], ['https://repository.example/paper.pdf'])

    def test_challenge_stops_same_host_and_records_diagnosis(self):
        with tempfile.TemporaryDirectory() as folder:
            session = Session([Response(data=b'<html>verify you are human</html>')])
            retriever = Retriever(folder, 's1', session=session, check_url=lambda u: None)
            self.assertEqual(retriever.request('https://example.org/a', 'direct'), (None, None))
            retriever.request('https://example.org/b', 'direct')
            self.assertEqual(len(session.calls), 1)
            self.assertEqual(retriever.history[0]['failure_code'], 'captcha_or_challenge')
            self.assertEqual(retriever.history[1]['failure_code'], 'circuit_open')

    def test_redirect_revalidated_and_tls_never_downgraded(self):
        with tempfile.TemporaryDirectory() as folder:
            session = Session([Response(302, headers={'Location': 'http://example.org/x'})])
            retriever = Retriever(folder, 's1', session=session, check_url=lambda u: None)
            retriever.request('https://example.org/x', 'direct')
            self.assertEqual(len(session.calls), 1)
            self.assertEqual(retriever.history[0]['failure_code'], 'tls_downgrade')

    def test_redirect_to_plain_http_is_upgraded_to_https(self):
        with tempfile.TemporaryDirectory() as folder:
            session = Session([Response(302, headers={'Location': 'http://publisher.example/article.pdf'}),
                               Response(data=b'%PDF-1.4 test')])
            retriever = Retriever(folder, 's1', session=session, check_url=lambda u: None)
            data, final = retriever.request('https://doi.org/10.1/x', 'doi')
            self.assertEqual((data, final), (b'%PDF-1.4 test', 'https://publisher.example/article.pdf'))
            self.assertTrue(all(call[0].startswith('https://') for call in session.calls))

    def test_a_record_without_any_location_is_not_reported_as_failed_routes(self):
        with tempfile.TemporaryDirectory() as folder:
            retriever = Retriever(folder, 's1', session=Session([]), check_url=lambda u: None)
            result = retriever.acquire({'source_id': 's1', 'title': 'Sin identificadores'})
            self.assertEqual((result['failure_code'], result['routes_consulted']), ('no_open_access_location', {}))

    def test_rate_limit_longer_than_budget_is_not_retried(self):
        with tempfile.TemporaryDirectory() as folder:
            session = Session([Response(429, headers={'Retry-After': '3600'})])
            retriever = Retriever(folder, 's1', seconds=1, session=session, check_url=lambda u: None)
            start = time.monotonic()
            retriever.request('https://example.org/x', 'direct')
            self.assertLess(time.monotonic() - start, 1)
            self.assertEqual(len(session.calls), 1)
            self.assertIn('example.org', retriever.circuit)

    def test_a_server_that_gives_the_date_to_come_back_is_left_alone_until_then(self):
        from datetime import datetime, timedelta, timezone
        from ez.acquisition import shared_until
        with tempfile.TemporaryDirectory() as folder:
            date = (datetime.now(timezone.utc) + timedelta(seconds=300)).strftime('%Y-%m-%dT%H:%M:%S%z')
            session = Session([Response(429, headers={'X-RateLimit-Retry-After': date})])
            root = Path(folder) / 'acquisition' / 's1'
            Retriever(root, 's1', session=session, check_url=lambda u: None).request('https://api.core.ac.uk/v3/search/works/?q=x', 'core')
            self.assertEqual(len(session.calls), 1)
            self.assertTrue(298 < shared_until(root.parent)['api.core.ac.uk'] - time.time() < 302)

    def test_the_few_questions_core_answers_are_kept_for_the_key_works(self):
        for more, asks in (({}, False), ({'key': True}, True)):
            with self.subTest(**more), tempfile.TemporaryDirectory() as folder, patch.dict('os.environ', {'EZRESEARCH_CORE_API_KEY': ''}):
                retriever, asked = Retriever(folder, 's1', session=Session([]), check_url=lambda u: None), []
                retriever.metadata = lambda url, provider: asked.append(provider) or {}
                retriever.locations({'doi': '10.1/x', **more})
                self.assertEqual(('core' in asked, 'openaire' in asked, 'core' in retriever.consulted), (asks, True, asks))

    def test_a_repository_whose_page_is_filled_by_a_script_gives_the_file(self):
        name = '9d960e1b-11a7-4234-b666-f4b00284ee19'
        page = (f'<html><meta name="citation_pdf_url" content="https://inner.local:4000/bitstreams/{name}/download">'
                f'<a href="/bitstreams/{name}/download">PDF</a></html>').encode()
        with tempfile.TemporaryDirectory() as folder:
            session = Session([Response(data=page), Response(404)])
            retriever = Retriever(folder, 's1', session=session, check_url=lambda u: None)
            retriever.acquire({'source_id': 's1'}, candidates=[('https://repository.example/items/1', 'openalex')])
            self.assertEqual([url for url, _ in session.calls],
                             ['https://repository.example/items/1', f'https://repository.example/server/api/core/bitstreams/{name}/content'])

    def test_the_copies_the_agent_found_are_tried_without_asking_the_indexes_again(self):
        with tempfile.TemporaryDirectory() as folder:
            session = Session([Response(404)])
            retriever = Retriever(folder, 's1', session=session, check_url=lambda u: None)
            result = retriever.acquire({'source_id': 's1', 'doi': '10.1/x', 'pdf_url': 'https://closed.example/x.pdf', 'found_copies': ['https://author.example/x.pdf']})
            self.assertEqual(([url for url, _ in session.calls], result['acquisition_status']), (['https://author.example/x.pdf'], 'manual_needed'))
            self.assertEqual(retriever.history[0]['provider'], 'web')

    def test_redirect_cannot_revisit_a_host_that_already_denied_access(self):
        with tempfile.TemporaryDirectory() as folder:
            session = Session([Response(403), Response(302, headers={'Location': 'https://denied.example/paper'})])
            retriever = Retriever(folder, 's1', session=session, check_url=lambda u: None)
            retriever.request('https://denied.example/first', 'direct')
            retriever.request('https://resolver.example/doi', 'doi')
            self.assertEqual(len(session.calls), 2)
            self.assertEqual(retriever.history[-1]['failure_code'], 'circuit_open')

    def test_malformed_provider_rows_do_not_discard_a_direct_location(self):
        def broken(url, provider):
            return {'locations': [None], 'results': None, 'resultList': None}
        with tempfile.TemporaryDirectory() as folder:
            retriever = Retriever(folder, 's1')
            with patch.object(retriever, 'metadata', side_effect=broken):
                locations = retriever.locations({'doi': '10.1234/example', 'pdf_url': 'https://repo.example/paper.pdf'})
            self.assertIn(('https://repo.example/paper.pdf', 'direct'), locations)
            self.assertIn('invalid_metadata', [r.get('failure_code') for r in retriever.history])

    def test_provider_identity_filters_and_repository_locations(self):
        doi = '10.1234/example'
        def metadata(url, provider):
            if provider == 'core':
                return {'results': [{'id': 1, 'doi': doi, 'downloadUrl': 'https://repo.example/a.pdf'},
                                    {'id': 2, 'doi': '10.1234/other', 'downloadUrl': 'https://wrong.example/b.pdf'}]}
            if provider == 'openaire':
                return {'results': [{'id': 'work1', 'pids': [{'scheme': 'doi', 'value': doi}], 'instances': [
                    {'accessRight': {'code': 'c_abf2'}, 'urls': ['https://repository.example/fulltext'], 'license': 'CC-BY'},
                    {'accessRight': {'code': 'c_14cb'}, 'urls': ['https://closed.example/fulltext']}]}]}
            return {}
        with tempfile.TemporaryDirectory() as folder:
            retriever = Retriever(folder, 's1')
            with patch.object(retriever, 'metadata', side_effect=metadata):
                locations = retriever.locations({'doi': doi, 'key': True, 'pdf_url': 'https://direct.example/a.pdf'})
            self.assertIn(('https://repo.example/a.pdf', 'core'), locations)
            self.assertIn(('https://repository.example/fulltext', 'openaire'), locations)
            self.assertFalse(any('wrong.example' in u or 'closed.example' in u for u, _ in locations))
            self.assertEqual(retriever.location_metadata['https://repository.example/fulltext']['license'], 'CC-BY')

    def test_archive_ambiguity_cannot_silently_select_supplement(self):
        buffer = io.BytesIO()
        with tarfile.open(fileobj=buffer, mode='w:gz') as archive:
            for name in ('../supplement.pdf', 'main.pdf'):
                payload = b'%PDF-invalid-but-multiple'
                member = tarfile.TarInfo(name); member.size = len(payload)
                archive.addfile(member, io.BytesIO(payload))
        with self.assertRaisesRegex(ValueError, 'ambiguous_archive'):
            archive_pdf(buffer.getvalue(), {})

    def test_fake_pdf_and_corrupt_pdf_are_distinct_from_download_success(self):
        with tempfile.TemporaryDirectory() as folder:
            session = Session([Response(data=b'<html>not a paper</html>'), Response(data=b'%PDF-1.4 invalid')])
            retriever = Retriever(folder, 's1', session=session, check_url=lambda u: None)
            with patch.object(retriever, 'locations', return_value=[('https://one.example/a', 'direct'), ('https://two.example/b', 'core')]):
                result = retriever.acquire({'source_id': 's1'})
            self.assertEqual(result['acquisition_status'], 'manual_needed')
            codes = [h.get('failure_code') for h in result['attempts']]
            self.assertIn('html_instead_of_pdf', codes)
            self.assertIn('corrupt_pdf', codes)

    def test_valid_pdf_is_preserved_but_identity_needs_review(self):
        buffer = io.BytesIO(); writer = PdfWriter(); writer.add_blank_page(width=72, height=72); writer.write(buffer)
        with tempfile.TemporaryDirectory() as folder:
            session = Session([Response(data=buffer.getvalue())])
            retriever = Retriever(folder, 's1', session=session, check_url=lambda u: None)
            with patch.object(retriever, 'locations', return_value=[('https://repo.example/paper.pdf?secret=never-log', 'direct')]):
                result = retriever.acquire({'source_id': 's1'})
            self.assertEqual(result['validation_status'], 'valid')
            self.assertEqual(result['identity_status'], 'needs_review')
            self.assertNotIn('secret', str(result['provenance']))
            self.assertNotIn('secret', str(result['attempts']))
            self.assertTrue(Path(result['pdf_path']).is_file())

    def test_known_pdf_is_tried_before_metadata_can_consume_the_budget(self):
        buffer = io.BytesIO(); writer = PdfWriter(); writer.add_blank_page(width=72, height=72); writer.write(buffer)
        with tempfile.TemporaryDirectory() as folder:
            retriever = Retriever(folder, 's1', session=Session([Response(data=buffer.getvalue())]), check_url=lambda u: None)
            with patch.object(retriever, 'locations', side_effect=AssertionError('Metadata lookup must be unnecessary')):
                result = retriever.acquire({'source_id': 's1', 'doi': '10.1234/example', 'pdf_url': 'https://repo.example/known.pdf'})
            self.assertEqual(result['validation_status'], 'valid')
            self.assertEqual(len(result['attempts']), 1)

    def test_many_openalex_locations_do_not_starve_other_providers(self):
        doi = '10.1234/example'
        def metadata(url, provider):
            if provider == 'openalex':
                return {'locations': [{'is_oa': True, 'pdf_url': f'https://repo.example/{n}.pdf'} for n in range(60)]}
            if provider == 'core':
                return {'results': [{'doi': doi, 'downloadUrl': 'https://core-repo.example/paper.pdf'}]}
            return {}
        with tempfile.TemporaryDirectory() as folder:
            retriever = Retriever(folder, 's1')
            with patch.object(retriever, 'metadata', side_effect=metadata):
                candidates = retriever.locations({'doi': doi, 'key': True})
            self.assertLess(next(i for i, (_, p) in enumerate(candidates) if p == 'core'), 5)
