"""Plain words and plain DOIs: the two normalisations that almost every module needs, and nothing else.

They lived in `acquisition`, which imports requests and BeautifulSoup to go out to the network. `recall`
imports it only for these two functions, and that cost 0,57 s of a 4,6 s call on Windows (2026-12-13):
a command that reads the corpus should not load an HTTP client to lowercase a word.
"""
import re
import unicodedata

# One findall per word, hundreds of thousands of them for a corpus of 30 PDFs: compiled once.
PLAIN_WORD = re.compile(r'[a-z0-9]+')
MARKUP = re.compile(r'<[^>]+>')
DOI_PREFIX = re.compile(r'^(?:https?://(?:dx\.)?doi\.org/|doi:\s*)')


def plain_words(value):
    """Lowercase ASCII words; drops markup, accents and symbols such as Greek letters."""
    value = MARKUP.sub(' ', str(value or ''))
    value = unicodedata.normalize('NFKD', unicodedata.normalize('NFKC', value)).encode('ascii', 'ignore').decode().casefold()
    return PLAIN_WORD.findall(value)


def normalize_doi(value):
    value = str(value or '').lower().strip()
    return DOI_PREFIX.sub('', value).strip().rstrip('.')
