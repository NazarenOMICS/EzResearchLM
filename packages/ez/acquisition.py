"""Bounded, provenance-preserving public acquisition. No access-control bypass."""
from datetime import datetime
from email.utils import parsedate_to_datetime
from hashlib import md5
import ipaddress
import io
import json
import os
from pathlib import Path
import re
import socket
import tarfile
import time
import unicodedata
from urllib.parse import urljoin, urlsplit, urlunsplit, quote

import requests
from bs4 import BeautifulSoup

from .contracts import now, digest
from .pdf import validate_pdf
# Re-exported: they used to live here, and callers that already load this module keep importing them from it.
from .words import normalize_doi, plain_words  # noqa: F401
from .state import atomic_json


def safe_url(url):
    parsed = urlsplit(url)
    return urlunsplit((parsed.scheme, parsed.netloc.split('@')[-1], parsed.path, '', ''))


def public_url(url):
    parsed = urlsplit(url)
    if parsed.scheme not in ('http', 'https') or not parsed.hostname or parsed.username or parsed.password:
        raise ValueError('unsupported_url')
    addresses = socket.getaddrinfo(parsed.hostname, parsed.port or (443 if parsed.scheme == 'https' else 80))
    if not addresses or any(not ipaddress.ip_address(a[4][0]).is_global for a in addresses):
        raise ValueError('non_public_url')


def failure(response, prefix=b''):
    text = prefix.decode('utf-8', errors='ignore').lower()
    if response.status_code == 429:
        return 'rate_limited'
    if any(x in text for x in ('captcha', 'cf-chl-', 'ddos-guard', 'verify you are human')):
        return 'captcha_or_challenge'
    if response.status_code == 401:
        return 'auth_required'
    if response.status_code == 403:
        return 'access_denied'
    if response.status_code == 404:
        return 'not_found'
    if response.status_code >= 500:
        return 'provider_unavailable'
    if response.status_code >= 400:
        return 'unknown_access_failure'
    if any(x in text for x in ('purchase this article', 'subscribe to access', 'access through your institution')):
        return 'paywall'
    return None


SHARED_CIRCUIT_SECONDS = 900


def shared_until(folder):
    path = Path(folder or '.') / 'circuit.json'
    try:
        hosts = json.loads(path.read_text(encoding='utf-8')) if folder is not None and path.is_file() else {}
    except (OSError, ValueError):
        return {}
    return {host: until for host, until in hosts.items() if isinstance(until, (int, float)) and until > time.time()}


def shared_circuit(folder):
    """Hosts that rate-limited another source of this run in the last minutes.

    Each source downloads in its own process, so a host's 429 was asked again by every source: CORE answered 429
    fourteen times in one live run (2026-10-12).
    """
    return set(shared_until(folder))


SHADOW = ('sci-hub', 'scihub', 'libgen', 'library.lol', 'annas-archive', 'z-lib', 'zlibrary', 'b-ok.', 'pdfdrive')


def shadow_library(url):
    return any(name in (urlsplit(url).hostname or '').casefold() for name in SHADOW)


def asked_wait(headers):
    """Seconds until the date a server gives after a 429: CORE does, and in a header of its own."""
    for name in ('Retry-After', 'X-RateLimit-Retry-After'):
        value = str(headers.get(name) or '').strip()
        for read in (lambda: datetime.strptime(value, '%Y-%m-%dT%H:%M:%S%z'), lambda: parsedate_to_datetime(value)):
            try:
                return max(1., read().timestamp() - time.time())
            except (ValueError, TypeError):
                continue
    return SHARED_CIRCUIT_SECONDS


def repository_files(final, links):
    """The address of the file itself in a DSpace 7 repository, which many universities use: its links lead to a page that a script fills in, and in one
    the address for indexers was that of an inner server (2026-12-29)."""
    found = [re.search(r'/bitstreams/([0-9a-f]{8}(?:-[0-9a-f]{4}){3}-[0-9a-f]{12})/(?:download|content)', link or '') for link in links]
    return [f'https://{urlsplit(final).hostname}/server/api/core/bitstreams/{m.group(1)}/content' for m in found if m]


def trip_shared_circuit(folder, host, seconds=SHARED_CIRCUIT_SECONDS):
    if folder is None:
        return
    path = Path(folder) / 'circuit.json'
    try:
        hosts = json.loads(path.read_text(encoding='utf-8')) if path.is_file() else {}
    except (OSError, ValueError):
        hosts = {}
    hosts[host] = time.time() + seconds
    try:
        atomic_json(path, hosts)
    except OSError:
        pass  # Parallel sources may write at once; losing one entry only costs one more request.


class Retriever:
    def __init__(self, root, source_id, seconds=600, attempts=3, *, session=None, check_url=public_url):
        self.root = Path(root)
        self.root.mkdir(parents=True, exist_ok=True)
        self.source_id = source_id
        self.deadline = time.monotonic() + seconds
        self.attempts = min(3, max(1, attempts))
        self.session = session or requests.Session()
        self.session.headers.update({'User-Agent': 'EZresearchLM/0.2 (academic acquisition; no access bypass)'})
        self.check_url = check_url
        self.history = []
        # Shared only among the sources of one run (<run>/acquisition/<source>); anywhere else it would leak across uses.
        self.shared = self.root.parent if self.root.parent.name == 'acquisition' else None
        self.circuit = set(shared_circuit(self.shared))
        self.location_metadata = {}
        self.consulted = {}

    def record(self, event):
        self.history.append(event)
        atomic_json(self.root / 'attempts.json', self.history)

    def request(self, url, provider):
        try:
            host = urlsplit(url).hostname
        except ValueError:
            self.record({'provider': provider, 'result': 'failed', 'failure_code': 'invalid_url', 'at': now()})
            return None, None
        if host in self.circuit:
            self.record({'provider': provider, 'url': safe_url(url), 'result': 'skipped', 'failure_code': 'circuit_open', 'at': now()})
            return None, None
        for attempt in range(1, self.attempts + 1):
            if time.monotonic() >= self.deadline:
                return None, None
            event = {'attempt_id': f'{self.source_id}-{len(self.history)+1}', 'source_id': self.source_id,
                     'provider': provider, 'url': safe_url(url), 'started_at': now(), 'attempt': attempt, 'result': 'started'}
            self.record(event)
            response = None
            data = bytearray()
            code = None
            try:
                current = url
                for _ in range(6):
                    if urlsplit(current).hostname in self.circuit:
                        raise ValueError('circuit_open')
                    self.check_url(current)
                    remaining = max(.1, self.deadline - time.monotonic())
                    headers = {}
                    if urlsplit(current).hostname == 'api.core.ac.uk' and os.environ.get('EZRESEARCH_CORE_API_KEY'):
                        headers['Authorization'] = 'Bearer ' + os.environ['EZRESEARCH_CORE_API_KEY']
                    response = self.session.get(current, timeout=(min(10, remaining), min(30, remaining)), stream=True, allow_redirects=False, headers=headers)
                    if response.status_code not in (301, 302, 303, 307, 308):
                        break
                    target = urljoin(current, response.headers.get('Location', ''))
                    if urlsplit(current).scheme == 'https' and urlsplit(target).scheme != 'https':
                        # Many publishers redirect to an http address that also serves https. Never fetch
                        # plain http: ask for the https version, unless that is the page we just left.
                        upgraded = urlsplit(target)._replace(scheme='https').geturl()
                        if urlsplit(target).scheme != 'http' or upgraded == current:
                            raise ValueError('tls_downgrade')
                        target = upgraded
                    response.close()
                    current = target
                else:
                    raise ValueError('redirect_limit')
                event.update(http_status=response.status_code, final_url=safe_url(current), content_type=response.headers.get('Content-Type', ''))
                for chunk in response.iter_content(65536):
                    data.extend(chunk)
                    if time.monotonic() > self.deadline:
                        raise TimeoutError()
                    if len(data) > 100 * 1024 * 1024:
                        raise ValueError('file_too_large')
                code = failure(response, bytes(data[:32768]))
                if not code:
                    event.update(result='received', bytes=len(data), ended_at=now())
                    atomic_json(self.root / 'attempts.json', self.history)
                    return bytes(data), current
            except requests.exceptions.SSLError:
                code = 'tls_error'
            except (requests.exceptions.Timeout, TimeoutError):
                code = 'network_timeout'
            except requests.exceptions.ConnectionError:
                code = 'connection_error'
            except requests.exceptions.RequestException:
                code = 'network_protocol_error'
            except (ValueError, OSError) as exc:
                code = str(exc) if isinstance(exc, ValueError) else 'dns_error'
            finally:
                if response is not None:
                    response.close()
            event.update(result='failed', failure_code=code, ended_at=now())
            atomic_json(self.root / 'attempts.json', self.history)
            if code in ('captcha_or_challenge', 'access_denied', 'auth_required'):
                self.circuit.add(host)
                self.circuit.add(urlsplit(current).hostname)
            if code not in ('network_timeout', 'connection_error', 'provider_unavailable', 'rate_limited'):
                break
            delay = 2 ** (attempt - 1)
            if response is not None and code == 'rate_limited':
                value = response.headers.get('Retry-After', '')
                try:
                    delay = max(delay, float(value))
                except ValueError:
                    # Unknown/date-shaped limits must not be ignored by immediately retrying: the run goes on without that host until then.
                    self.circuit.add(host)
                    trip_shared_circuit(self.shared, host, asked_wait(response.headers))
                    break
            if time.monotonic() + delay >= self.deadline or attempt == self.attempts:
                if code == 'rate_limited':
                    self.circuit.add(host)
                    trip_shared_circuit(self.shared, host)
                break
            time.sleep(delay)
        return None, None

    def metadata(self, url, provider):
        data, _ = self.request(url, provider)
        if data:
            try:
                value = json.loads(data)
                if not isinstance(value, dict):
                    raise ValueError('metadata must be an object')
                return value
            except (ValueError, UnicodeDecodeError):
                self.record({'provider': provider, 'result': 'failed', 'failure_code': 'invalid_metadata', 'at': now()})
        return {}

    def locations(self, record):
        """Resolve all applicable OA locations, even if an earlier URL exists."""
        candidates = [(u, 'direct') for u in [record.get('pdf_url'), *self.strings(record.get('pdf_urls') or [], 'input')] if isinstance(u, str) and u]
        doi = normalize_doi(record.get('doi'))
        pmcid = record.get('pmcid')
        if doi:
            candidates.append(('https://doi.org/' + quote(doi, safe='/'), 'doi'))
            data = self.metadata('https://api.openalex.org/works/https://doi.org/' + quote(doi, safe='/'), 'openalex')
            for location in self.rows(data.get('locations', []), 'openalex'):
                if location.get('is_oa'):
                    for key in ('pdf_url', 'landing_page_url'):
                        if isinstance(location.get(key), str) and location[key]:
                            candidates.append((location[key], 'openalex'))
                            self.location_metadata[location[key]] = {'license': location.get('license'), 'version': location.get('version'), 'source': location.get('source')}
            email = os.environ.get('PAPER_SEARCH_MCP_UNPAYWALL_EMAIL') or os.environ.get('UNPAYWALL_EMAIL')
            if email:
                data = self.metadata('https://api.unpaywall.org/v2/' + quote(doi, safe='/') + '?email=' + quote(email), 'unpaywall')
                for location in self.rows(data.get('oa_locations', []), 'unpaywall'):
                    for key in ('url_for_pdf', 'url'):
                        if isinstance(location.get(key), str) and location[key]:
                            candidates.append((location[key], 'unpaywall'))
                            self.location_metadata[location[key]] = {'license': location.get('license'), 'version': location.get('version'), 'host_type': location.get('host_type')}
            else:
                self.record({'provider': 'unpaywall', 'result': 'skipped', 'failure_code': 'missing_email', 'at': now()})
        query = 'DOI:' + doi if doi else ('EXT_ID:' + str(record['pmid']) if record.get('pmid') else '')
        if query:
            data = self.metadata('https://www.ebi.ac.uk/europepmc/webservices/rest/search?format=json&query=' + quote(query), 'europepmc')
            result_list = data.get('resultList')
            for row in self.rows(result_list.get('result', []) if isinstance(result_list, dict) else [], 'europepmc'):
                if isinstance(row.get('pmcid'), str):
                    pmcid = pmcid or row['pmcid']
        if isinstance(pmcid, str) and re.fullmatch(r'PMC\d+', pmcid):
            from .pmc import locations as pmc_locations
            candidates.extend(pmc_locations(self, dict(record, pmcid=pmcid)))
            candidates.append(('https://europepmc.org/articles/' + pmcid + '?pdf=render', 'europepmc'))
        # Without a key CORE answers ten requests every ten minutes, and any forty articles spent them before the ones that mattered (2026-12-29).
        ask_core = bool(doi and (record.get('key') or os.environ.get('EZRESEARCH_CORE_API_KEY')))
        if ask_core:
            data = self.metadata('https://api.core.ac.uk/v3/search/works/?q=' + quote('doi:"' + doi + '"') + '&limit=5', 'core')
            for work in self.rows(data.get('results', []), 'core'):
                if normalize_doi(work.get('doi')) != doi:
                    continue
                rows = [work]
                # Output-level URLs often contain the repository's full text.
                for output_url in self.strings(work.get('outputs') or [], 'core')[:3]:
                    if isinstance(output_url, str) and re.fullmatch(r'https://api\.core\.ac\.uk/v3/outputs/\d+', output_url):
                        rows.append(self.metadata(output_url, 'core'))
                for row in rows:
                    for url in [row.get('downloadUrl'), *self.strings(row.get('sourceFulltextUrls') or [], 'core')]:
                        if isinstance(url, str) and url:
                            candidates.append((url, 'core'))
                            self.location_metadata[url] = {'record_id': row.get('id'), 'license': row.get('license'), 'version': row.get('documentType')}
        if doi:
            data = self.metadata('https://api.openaire.eu/graph/v3/research-products?pid=' + quote(doi) + '&pageSize=5', 'openaire')
            for work in self.rows(data.get('results', []), 'openaire'):
                if not any(p.get('scheme') == 'doi' and normalize_doi(p.get('value')) == doi for p in self.rows(work.get('pids', []), 'openaire')):
                    continue
                for instance in self.rows(work.get('instances', []), 'openaire'):
                    access = instance.get('accessRight')
                    if not isinstance(access, dict) or access.get('code') != 'c_abf2':
                        continue
                    for url in self.strings(instance.get('urls') or [], 'openaire'):
                        if isinstance(url, str) and url:
                            candidates.append((url, 'openaire'))
                            self.location_metadata[url] = {'record_id': work.get('id'), 'license': instance.get('license'), 'version': work.get('version'), 'repository': instance.get('hostedBy')}
        # Which indexes were asked and how many locations each offered: a failed source with only
        # zeros was never openly available, which is different from a route that failed.
        asked = ['openalex', 'unpaywall'] if doi else []
        asked += ['europepmc'] if query else []
        asked += [*(['core'] if ask_core else []), 'openaire'] if doi else []
        if not os.environ.get('PAPER_SEARCH_MCP_UNPAYWALL_EMAIL') and not os.environ.get('UNPAYWALL_EMAIL'):
            asked = [a for a in asked if a != 'unpaywall']
        for provider in asked:
            self.consulted[provider] = sum(1 for c in candidates if c[1] == provider)
        # Fairly interleave providers so a long location list from one API does
        # not consume the bounded route count before PMC or other repositories.
        groups = {}
        for candidate in dict.fromkeys(candidates):
            groups.setdefault(candidate[1], []).append(candidate)
        order = [p for p in ('direct', 'pmc_cloud', 'doi', 'europepmc', 'openalex', 'unpaywall', 'core', 'openaire') if p in groups]
        return [groups[p][index] for index in range(max((len(v) for v in groups.values()), default=0))
                for p in order if index < len(groups[p])]

    def rows(self, value, provider):
        if not isinstance(value, list):
            self.record({'provider': provider, 'result': 'failed', 'failure_code': 'invalid_metadata', 'at': now()})
            return []
        if any(not isinstance(row, dict) for row in value):
            self.record({'provider': provider, 'result': 'failed', 'failure_code': 'invalid_metadata', 'at': now()})
        return [row for row in value if isinstance(row, dict)]

    def strings(self, value, provider):
        if not isinstance(value, list):
            self.record({'provider': provider, 'result': 'failed', 'failure_code': 'invalid_metadata', 'at': now()})
            return []
        return [item for item in value if isinstance(item, str) and item]

    def other_versions(self, record):
        """Open copies of the same work registered on their own, as a working paper is. One that a tutor named was open in the series of an
        institute while every route of its DOI was closed (2026-12-28). Same authors and nearly the same title; what the page prints is still
        checked, and a title that is not quite the same is asked about."""
        from .presenter import author_list, surname
        authors = record.get('authors') or []
        names = [''.join(plain_words(surname(a))) for a in (authors if isinstance(authors, list) else author_list(record))]
        title = [word for word in plain_words(record.get('title')) if len(word) > 2 and word not in ('and', 'the', 'for')]
        if len(title) < 4 or not names or not all(names):
            return []
        data = self.metadata('https://api.openalex.org/works?per-page=15&select=id,doi,title,type,authorships,locations&filter='
                             + quote('title.search:' + ' '.join(title[:8])), 'openalex')
        found = []
        for work in self.rows(data.get('results', []), 'openalex'):
            signers = [''.join(plain_words(((a or {}).get('author') or {}).get('display_name'))) for a in work.get('authorships') or []]
            words = set(plain_words(work.get('title')))
            if (work.get('type') == 'dataset' or normalize_doi(work.get('doi')) == normalize_doi(record.get('doi') or 'x') or len(signers) != len(names)
                    or not all(any(name in signer for signer in signers) for name in names) or sum(word in words for word in title) < 0.7 * len(title)):
                continue
            for location in self.rows(work.get('locations') or [], 'openalex'):
                url = location.get('pdf_url') or location.get('landing_page_url')
                # A DOI only leads back to a page like the one that was just closed.
                if location.get('is_oa') and isinstance(url, str) and url and '//doi.org/' not in url:
                    found.append((url, 'openalex'))
                    self.location_metadata[url] = {'license': location.get('license'), 'version': location.get('version'), 'source': location.get('source'),
                                                   'other_version': work.get('title')}
        return list(dict.fromkeys(found))[:6]

    def acquire(self, record, *, candidates=None):
        if candidates is None and record.get('found_copies'):
            # The indexes were already asked; these the agent found on the web.
            candidates = [(u, 'web') for u in self.strings(record['found_copies'], 'web')]
        resolved = searched = candidates is not None
        # Try already-known PDF locations before spending their time budget on
        # discovery APIs. Resolve additional routes only after those fail.
        candidates = ([(u, 'direct') for u in [record.get('pdf_url'), *self.strings(record.get('pdf_urls') or [], 'input')]
                       if isinstance(u, str) and u] if candidates is None else list(candidates))
        seen = set()
        while candidates or not (resolved and searched):
            if not candidates:
                if resolved:
                    searched, candidates = True, self.other_versions(record)
                else:
                    resolved, candidates = True, self.locations(record)
                continue
            url, provider = candidates.pop(0)
            if len(seen) >= 40 or time.monotonic() >= self.deadline:
                break
            if url in seen:
                continue
            seen.add(url)
            data, final = self.request(url, provider)
            if not data:
                continue
            location = self.location_metadata.get(url, {})
            expected_md5 = location.get('expected_md5')
            if expected_md5 and md5(data).hexdigest() != expected_md5:
                self.record({'provider': provider, 'result': 'failed', 'failure_code': 'provider_checksum_mismatch', 'at': now()})
                continue
            if provider == 'pmc_oa' and data.startswith(b'\x1f\x8b'):
                try:
                    data = archive_pdf(data, record)
                except ValueError as exc:
                    self.record({'provider': provider, 'url': safe_url(final), 'result': 'failed', 'failure_code': str(exc), 'at': now()})
                    continue
            if not data.lstrip().startswith(b'%PDF-'):
                soup = BeautifulSoup(data[:2 * 1024 * 1024], 'html.parser')
                links = [x.get('content') for x in soup.select('meta[name="citation_pdf_url"]')]
                links += [x.get('href') for x in soup.select('a[href]') if '.pdf' in x.get('href', '').lower()]
                files = repository_files(final, [x.get('content') for x in soup.select('meta[name="citation_pdf_url"]')] + [x.get('href') for x in soup.select('a[href]')])
                links = [*files[:3], *(x for x in links if x and '/bitstreams/' not in x), *(x for x in links if x and '/bitstreams/' in x and not files)]
                if len(seen) < 20 and len(candidates) < 80:
                    for link in links[:5]:
                        if link:
                            child = urljoin(final, link)
                            candidates.append((child, provider))
                            self.location_metadata[child] = self.location_metadata.get(url, {})
                self.record({'provider': provider, 'url': safe_url(final), 'result': 'failed', 'failure_code': 'html_instead_of_pdf', 'at': now()})
                continue
            candidate = self.root / 'candidate.pdf'
            candidate.write_bytes(data)
            validation = validate_pdf(candidate)
            if validation['status'] != 'valid':
                self.record({'provider': provider, 'result': 'failed', 'failure_code': validation['reason'], 'at': now()})
                continue
            identity = verify_identity(candidate, record, provider)
            if location.get('requires_version_review') or location.get('is_retracted'):
                identity = 'needs_review'
            output = self.root / (validation['sha256'] + '.pdf')
            if not output.exists():
                os.replace(candidate, output)
            result = dict(record, pdf_path=str(output.resolve()), pdf_source=provider, validation_status='valid',
                          content_sha256=validation['sha256'], identity_status=identity, acquisition_status='downloaded', notebook_status='pending')
            result['provenance'] = {'requested_url': safe_url(url), 'final_url': safe_url(final), 'acquired_at': now(),
                                    'validation': validation, 'location': self.location_metadata.get(url, {}),
                                    'acquisition_policy': 'public_route', 'source_version': self.location_metadata.get(url, {}).get('version') or 'unknown'}
            result['attempts'] = self.history
            return result
        reason = 'source_budget_exhausted' if time.monotonic() >= self.deadline else 'candidate_limit' if len(seen) >= 40 else \
            'routes_exhausted' if seen else 'no_open_access_location'
        return dict(record, acquisition_status='manual_needed', validation_status='unknown', failure_code=reason,
                    attempts=self.history, routes_consulted=self.consulted)




def archive_pdf(data, record):
    """Read bounded archive members in memory, never extract paths or pick alphabetically."""
    pdfs = []
    total = 0
    try:
        with tarfile.open(fileobj=io.BytesIO(data), mode='r:gz') as archive:
            for index, member in enumerate(archive):
                total += member.size
                if index >= 1000 or total > 200 * 1024 * 1024:
                    raise ValueError('archive_limit')
                if not member.isfile() or not member.name.lower().endswith('.pdf'):
                    continue
                if member.size > 100 * 1024 * 1024:
                    raise ValueError('archive_limit')
                stream = archive.extractfile(member)
                payload = stream.read(member.size + 1)
                if len(payload) != member.size:
                    raise ValueError('corrupt_archive')
                pdfs.append(payload)
    except (tarfile.TarError, EOFError, OSError) as exc:
        raise ValueError('corrupt_archive') from exc
    if len(pdfs) == 1:
        return pdfs[0]
    doi = normalize_doi(record.get('doi'))
    matched = []
    if doi:
        from .pdftext import header
        for payload in pdfs:
            try:
                if header_identity(*header(payload), record) == 'verified':
                    matched.append(payload)
            except Exception:
                continue
    if len(matched) != 1:
        raise ValueError('ambiguous_archive' if pdfs else 'archive_without_pdf')
    return matched[0]


PMCID_ROUTES = ('pmc_cloud', 'pmc_oa', 'europepmc')


def verify_identity(path, record, provider=None):
    if record.get('identifier_conflicts'):
        return 'needs_review'
    from .pdftext import header
    try:
        return header_identity(*header(path), record, provider)
    except Exception:
        return 'needs_review'




# A first page may print its own DOI at the foot of its first column, past the header (5 of 30 articles, 2026-12-25).
HEADER, FIRST_PAGE = 4000, 6000
DOI_AT_LINE_END = re.compile(r'(10\.\d{4,9}/(?:[^\s<>]*[/-])?)[ \t]*\r?\n[ \t]*(?=\w)')


# «Correction» heads a notice; in the middle of an abstract it is a word like any other («error correction»).
NOTICE = r'\b(?:addendum|corrigendum|erratum|retraction|correction (?:to|notice))\b|^\W*(?:\w+\W+){0,12}correction\s*[:\n]'
ABOUT_ANOTHER = re.compile(NOTICE + r'|\b(?:comments?|reply|response|discussion) (?:on|to|of)\b', re.I)


def signed(text, record):
    """Whether the first page prints the whole title and every author of a record. An author's own copy, or arXiv's, never prints the DOI of
    the journal: of 20 articles downloaded for one question EZ recognised none and asked the person for all of them, and 19 were this
    (2026-12-28). A comment prints the title of what it comments on, sometimes by the same authors."""
    from .presenter import author_list, surname
    head = text[:HEADER]
    title, page = plain_words(record.get('title')), ''.join(plain_words(head))
    authors = record.get('authors') if isinstance(record.get('authors'), list) else author_list(record)
    names = [''.join(plain_words(surname(author))) for author in authors]
    return len(title) >= 5 and bool(names) and all(name and name in page for name in names) and ''.join(title) in page \
        and not (ABOUT_ANOTHER.search(text[:600]) and not ABOUT_ANOTHER.search(record['title']))


def header_identity(text, metadata, record, provider=None):
    """Conservative identity: the complete title plus one stable identifier of the same work, or plus every one of its authors when the
    page prints no identifier.

    A correction notice repeats the original title and DOI, so it always needs review.
    """
    try:
        text = unicodedata.normalize('NFKC', text or '').casefold()
        metadata = unicodedata.normalize('NFKC', str(metadata or {})).casefold()
        if re.search(NOTICE, text[:1800] + '\n' + metadata):
            return 'needs_review'
        # Fonts may extract ligatures as "scienti fic". Compare the full title's
        # characters in the header, without permitting approximate title matches.
        title_words = plain_words(record.get('title'))
        title_matches = len(title_words) >= 3 and ''.join(title_words) in ''.join(plain_words(text[:4000]))
        if not title_matches:
            return 'needs_review'
        # A DOI broken across lines ("https://doi.org/10.1128/" + "mBio.02213-16") is joined back; only after "/" or "-",
        # since a line ending in "." is usually the sentence's own period.
        joined = DOI_AT_LINE_END.sub(r'\1', text)
        window = HEADER if re.search(r'10\.\d{4,9}/', joined[:HEADER] + '\n' + metadata) else FIRST_PAGE
        identity_text = joined[:window] + '\n' + metadata
        doi = normalize_doi(record.get('doi'))
        listed = [value.rstrip('.,;:)]}') for value in re.findall(r'10\.\d{4,9}/[^\s<>|\x27\x22]+', identity_text)]
        # «10.1145/nnnnnnn.nnnnnnn» is the blank of a template that the authors did not fill in.
        listed = [value for value in listed if 'nnnn' not in value]
        found_dois = set(listed)
        # The DOI must end there: a following letter, slash or ".x" would make it another, longer DOI; a sentence's
        # closing period does not.
        own_doi = bool(doi) and bool(re.search(re.escape(doi) + r'(?![\w/-]|\.[\w/-])', identity_text))
        # Other DOIs (data, related articles) are tolerated only after the work's own DOI.
        if own_doi and listed and listed[0] == doi:
            return 'verified'
        if own_doi:
            return 'needs_review'
        # Not another work's: the one of its arXiv copy, its own cut at the end of a line, and the number Zenodo gives to one version of it.
        found_dois = {value for value in found_dois if not value.startswith('10.48550/arxiv.') and not doi.startswith(value)
                      and not (value.startswith('10.5281/zenodo.') and doi.startswith('10.5281/zenodo.'))}
        if doi and found_dois:
            return 'needs_review'  # the header names another work's DOI and not this one
        pmid = str(record.get('pmid') or '').strip()
        pmcid = str(record.get('pmcid') or '').strip().casefold()
        if pmcid and re.search(re.escape(pmcid) + r'(?!\d)', identity_text):
            return 'verified'
        if pmid and re.search(r'pmid:?\s*' + re.escape(pmid) + r'(?!\d)', identity_text):
            return 'verified'
        if pmcid and provider in PMCID_ROUTES:
            return 'verified'  # fetched from PMC by this PMCID and the complete title matches
        # A record without DOI cannot be contradicted by the one the page prints.
        if (not doi or not found_dois) and signed(text, record):
            return 'verified'
    except Exception:
        pass
    return 'needs_review'


def main():
    import argparse
    parser = argparse.ArgumentParser()
    parser.add_argument('--record', required=True)
    parser.add_argument('--output', required=True)
    parser.add_argument('--seconds', type=int, default=600)
    parser.add_argument('--attempts', type=int, default=3)
    args = parser.parse_args()
    record = json.loads(Path(args.record).read_text(encoding='utf-8-sig'))
    result = Retriever(Path(args.output).parent, record['source_id'], args.seconds, args.attempts).acquire(record)
    if result.get('doi') and result.get('identity_status') == 'verified':
        from .adding import crossref
        from .library import cited_as
        # An index gives the year it was put online; the reference carries the one of the volume, and the answer has to say the same.
        result = cited_as(result, crossref(result['doi']))
    result['acquisition_input_hash'] = digest(record)
    atomic_json(args.output, result)
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
