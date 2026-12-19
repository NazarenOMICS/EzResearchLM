"""Reproducible offline comparison using generated synthetic PDFs only.

No input corpus, network, NotebookLM or model. Reports bytes/latencies, never passages.
Run from the isolated harness with PYTHONPATH=packages;tests.
"""
import argparse
from contextlib import redirect_stdout
from io import StringIO
import json
from pathlib import Path
from statistics import median
import sys
import tempfile
from time import perf_counter

from ez import cli, local_pdf
from ez.state import atomic_json


def output_bytes(value):
    output = StringIO()
    with redirect_stdout(output):
        cli.emit(value, machine=True)
    return len(output.getvalue().encode('utf-8'))


def profile(repeats=3):
    # Test-only fixture generator is intentionally shared with the extraction tests.
    sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'tests'))
    from local_pdf_fixture import fixture, QUOTE
    synthetic_pages = ['Synthetic page %d\n' % n + '\n'.join(
        'Synthetic line %d: this fictional blue counter example provides layout text only, without scientific evidence.' % i
        for i in range(30)) for n in range(1, 41)]
    synthetic_pages[1] += '\n' + QUOTE
    with tempfile.TemporaryDirectory(prefix='ez-local-pdf-synthetic-') as temporary:
        root = Path(temporary)
        folder, source = fixture(root, pages=synthetic_pages)
        stages = {
            'directed_two_pages': lambda: local_pdf.read(root, 'synthetic', 'blue counter', 's1', '2-3'),
            'lexical_ranked_pages': lambda: local_pdf.read(root, 'synthetic', 'blue counter', 's1'),
            'full_text_baseline': lambda: {'kind': 'synthetic_full_text_baseline', 'source': local_pdf.about(source),
                                         'pages': local_pdf.checked_pages(root, source)[1]},
            'register_proposal': lambda: local_pdf.register(root, 'synthetic', 's1', 'What changed?',
                                                           'The synthetic counter changed.', 2, QUOTE),
        }
        results = {}
        for name, operation in stages.items():
            seconds, sizes = [], []
            for _ in range(repeats):
                start = perf_counter()
                value = operation()
                sizes.append(output_bytes(value))
                seconds.append(perf_counter() - start)
            results[name] = {'seconds': seconds, 'median_seconds': median(seconds), 'response_bytes': sizes,
                             'median_response_bytes': median(sizes)}
        proposal_id = next(iter(local_pdf.load_claims(root, 'synthetic')))
        for name, operation in {
            'recover_proposal': lambda: local_pdf.proposals(root, 'synthetic', proposal_id),
            'check_proposal_marker': lambda: local_pdf.proposals(root, 'synthetic', check_text=f'[EZ:{proposal_id}]'),
        }.items():
            seconds, sizes = [], []
            for _ in range(repeats):
                start = perf_counter()
                sizes.append(output_bytes(operation()))
                seconds.append(perf_counter() - start)
            results[name] = {'seconds': seconds, 'median_seconds': median(seconds), 'response_bytes': sizes,
                             'median_response_bytes': median(sizes)}
        return {'provenance': 'generated_synthetic_PDF_only', 'pages': len(synthetic_pages),
                'pdf_bytes': Path(source['pdf_path']).stat().st_size,
                'pdf_sha256': source['content_sha256'], 'journal_bytes': (folder / 'events.jsonl').stat().st_size,
                'repeats': repeats, 'stages': results,
                'limitations': 'Same-process local function calls plus CLI JSON serialization on this machine. '
                               'Includes integrity checks; first and repeated calls are reported individually. '
                               'The full-text baseline returns all extracted page text, not a model answer or an old CLI. '
                               'Synthetic pages and small synthetic journals do not establish real-corpus latency, '
                               'semantic answer quality, token carry, paid cost or research savings.'}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output', type=Path)
    parser.add_argument('--repeats', type=int, default=3, choices=range(1, 21))
    args = parser.parse_args()
    result = profile(args.repeats)
    if args.output:
        atomic_json(args.output, result)
    print(json.dumps(result, ensure_ascii=False))


if __name__ == '__main__':
    main()
