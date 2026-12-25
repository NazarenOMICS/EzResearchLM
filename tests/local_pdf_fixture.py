"""Explicitly synthetic PDF pages and canonical offline manifests; no research content."""
from hashlib import sha256

from pypdf import PdfWriter
from pypdf.generic import DecodedStreamObject, DictionaryObject, NameObject

from ez.cli import create_run
from ez.contracts import digest
from ez.state import Store, lock

QUOTE = 'The synthetic blue counter changed from -2 to +3 units.'
PAGES = ['Synthetic document. Methods. This fixture has no scientific content.',
         'Results\n' + QUOTE + '\nThe example concerns the blue counter only, with no causal conclusion.',
         'Discussion\nAnother fictional report by Example (2019) described a green counter. '
         'This is an attribution to that other report, not a result of this fixture.',
         'References\nExample (2019). A fictional description of the green counter.', '']


def make_pdf(path, pages):
    writer = PdfWriter()
    font = DictionaryObject({NameObject('/Type'): NameObject('/Font'), NameObject('/Subtype'): NameObject('/Type1'),
                             NameObject('/BaseFont'): NameObject('/Helvetica')})
    font_ref = writer._add_object(font)
    for text in pages:
        page = writer.add_blank_page(width=1000, height=1000)
        page[NameObject('/Resources')] = DictionaryObject({NameObject('/Font'): DictionaryObject({NameObject('/F1'): font_ref})})
        stream = DecodedStreamObject()
        lines = ['BT /F1 12 Tf 30 970 Td 16 TL']
        for line in text.splitlines():
            escaped = line.replace('\\', '\\\\').replace('(', '\\(').replace(')', '\\)')
            lines.append(f'({escaped}) Tj T*')
        lines.append('ET')
        stream.set_data('\n'.join(lines).encode('ascii'))
        page[NameObject('/Contents')] = writer._add_object(stream)
    with path.open('wb') as handle:
        writer.write(handle)


def fixture(root, project='synthetic', source_id='s1', pages=None, doi='10.0000/synthetic'):
    folder, state = create_run(root, 'Synthetic local PDF fixture', {'project': project})
    pdf = folder / 'synthetic.pdf'
    make_pdf(pdf, PAGES if pages is None else pages)
    source = {'source_id': source_id, 'title': 'Synthetic document for offline tests', 'authors': ['Example A'], 'year': 2026,
              'doi': doi, 'pdf_path': str(pdf), 'content_sha256': sha256(pdf.read_bytes()).hexdigest(),
              'validation_status': 'valid', 'identity_status': 'verified', 'notebook_status': 'pending',
              'acquisition_status': 'downloaded'}
    state['sources_hash'] = digest([source])
    with lock(folder):
        Store(folder).commit(state, {'sources.json': [source]})
    return folder, source
