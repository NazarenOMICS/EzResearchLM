"""EZ as an MCP server for Claude Desktop: a thin adapter over the ez CLI.

Every tool runs the same `ez` command a host agent would run, so contracts,
screening, verification and integrity rules are identical. The agent in Claude
Desktop cannot read local files, so `ez_read` exposes a run's working files and
`ez_submit` writes the documents the agent prepares.
"""
from hashlib import sha256
import json
import os
from pathlib import Path
import subprocess
import sys

from .paths import contained, data_root, load_environment, runtime_root

INSTRUCTIONS = ('Eres EZ, un asistente de investigación bibliográfica que trabaja con NotebookLM. Antes de investigar, '
                'llama a ez_guide y síguela; cuando una pausa nombre una sección (corpus, entrega, referencia), léela con '
                'ez_guide(section). Con una persona nueva, empieza por el onboarding de la guía: '
                'ez_setup y sus pasos de a uno, sin mostrar comandos. Nunca afirmes nada de la literatura desde tu memoria: solo '
                'entrega afirmaciones de EZ con citation, contexto y marcador. Tras la entrega, ez_support dice qué estudio respalda cada una '
                'y cuál solo la menciona: va antes de responder. '
                'Usa ez_plan y ez_screen para plan y cribado; ez_submit importa propuestas revisadas. '
                'No pidas al usuario que escriba JSON. Recall recupera coincidencias, no prueba suficiencia; '
                'ez_recall(full=True) amplía la evidencia omitida. Para un único PDF existente identificado, ez_pdf '
                'lee páginas sin NotebookLM; ez_pdf_claim registra una propuesta del lector con literalidad y página, '
                'nunca un dictamen semántico. ez_pdf_claims recupera propuestas y comprueba borradores aun sin respuesta '
                'NotebookLM previa. Conserva atribución/contexto y no infieras ausencia de falta de coincidencias. ez_continue y '
                'ez_submit corren en segundo plano: espera y consulta ez_status sin relanzar la operación ni cerrar tu '
                'turno; NotebookLM se usa solo a través de EZ, nunca por su web ni por otro navegador; '
                'cada pregunta a NotebookLM tarda alrededor de un minuto, igual que en su web.')
READABLE = ('research-contract.json', 'host-request.md', 'screening-request.json', 'review-request.json', 'pdf-request.md', 'copies-request.json',
            'sources.json', 'answer.json', 'report.md', 'run-state.json', 'qa/manifest.json')
MAX_TEXT = 200_000
JOB_FILE = '.ez-job.json'
JOB_SECONDS = 7200


def root():
    load_environment()
    return Path(os.environ.get('EZRESEARCH_RUNS_ROOT') or data_root()).expanduser().resolve()


def ez(*arguments, seconds=3500):
    """Run one ez command and return its JSON result with the exit code."""
    from ez.process import HIDDEN
    command = [sys.executable, '-m', 'ez.cli', '--root', str(root()), *map(str, arguments), '--json']
    try:
        # The MCP server runs long operations as its own detached jobs; the CLI's worker would detach them twice.
        result = subprocess.run(command, capture_output=True, text=True, encoding='utf-8', timeout=seconds,
                                stdin=subprocess.DEVNULL, env=dict(os.environ, EZRESEARCH_FOREGROUND='1'), **HIDDEN)
    except subprocess.TimeoutExpired:
        return {'exit_code': None, 'error': 'timeout', 'next_action': 'La operación superó el tiempo de la herramienta; '
                'el trabajo quedó guardado. Consulta ez_status y continúa con ez_continue.'}
    try:
        value = json.loads(result.stdout)
    except ValueError:
        value = {'error': 'unreadable_output', 'stderr': result.stderr[-2000:]}
    return dict(value if isinstance(value, dict) else {'result': value}, exit_code=result.returncode)


def job_path(folder):
    return Path(folder) / JOB_FILE


def job_state(folder):
    """The background operation of a run, if any: running, finished with its result, or abandoned."""
    from datetime import datetime, timezone
    path = job_path(folder)
    if not path.exists():
        return None
    job = json.loads(path.read_text(encoding='utf-8'))
    if not job.get('finished_at'):
        started = datetime.fromisoformat(job['started_at'])
        job['running'] = (datetime.now(timezone.utc) - started).total_seconds() < JOB_SECONDS + 60
    return job


def start_job(folder, arguments):
    """Long operations run detached: the tool returns at once and the agent follows progress with ez_status."""
    from datetime import datetime, timezone
    current = job_state(folder)
    if current and current.get('running'):
        return {'started': False, 'running': True, 'command': current['command'],
                'next_action': 'Ya hay una operación en curso en esta corrida. Consulta ez_status hasta que termine.'}
    job = {'command': list(arguments), 'started_at': datetime.now(timezone.utc).isoformat(), 'finished_at': None}
    job_path(folder).write_text(json.dumps(job, ensure_ascii=False), encoding='utf-8')
    from ez.process import start_alone
    start_alone([sys.executable, '-m', 'ez.mcp_server', '--job', str(folder), *map(str, arguments)],
                stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    return {'started': True, 'command': job['command'],
            'next_action': 'EZ trabaja en segundo plano. Cada pregunta a NotebookLM tarda alrededor de un minuto; consulta '
                           'ez_status cada uno o dos minutos y avisa al usuario qué está haciendo.'}


def run_job(folder, arguments):
    from datetime import datetime, timezone
    result = ez(*arguments, seconds=JOB_SECONDS)
    job = json.loads(job_path(folder).read_text(encoding='utf-8'))
    job.update(finished_at=datetime.now(timezone.utc).isoformat(), exit_code=result.get('exit_code'),
               next_action=result.get('next_action'), error=result.get('error'))
    job_path(folder).write_text(json.dumps(job, ensure_ascii=False), encoding='utf-8')


def run_folder(run):
    path = Path(run)
    return path.resolve() if path.is_dir() else contained(root(), run)


GUIDE_SECTIONS = {'corpus': 'agent/corpus.md', 'entrega': 'agent/entrega.md', 'referencia': 'agent/referencia.md'}


def ez_guide(section: str | None = None):
    """Guía de EZ para el agente. Sin section: cómo hablar con la persona (léela antes de empezar). Con section
    'corpus' (plan, cribado, PDFs), 'entrega' (entrega, verificación, redacción) o 'referencia' (estados, notebook,
    consentimiento): esa parte, cuando una pausa la nombre."""
    docs = runtime_root() / 'docs'
    names = [GUIDE_SECTIONS[section]] if section in GUIDE_SECTIONS else ['ez-host-operator.md', 'ez-user-guide.md']
    parts = [(docs / name).read_text(encoding='utf-8-sig') for name in names if (docs / name).exists()]
    return '\n\n---\n\n'.join(parts) or 'No se encontró la guía; instala EZ completo.'


def ez_setup(check: bool = True, install_notebooklm: bool = False):
    """Comprueba el entorno; con install_notebooklm instala la herramienta de NotebookLM en un entorno aislado."""
    arguments = ['setup'] + (['--check'] if check and not install_notebooklm else []) + (['--install-notebooklm'] if install_notebooklm else [])
    return ez(*arguments, seconds=900)


def ez_login():
    """Abre el inicio de sesión de NotebookLM en el navegador del usuario. EZ nunca lee ni copia cookies."""
    state = ez('setup', '--check', seconds=120)
    command = state.get('login_command')
    if not command:
        return dict(state, next_action='No hay un comando de inicio de sesión disponible; instala NotebookLM con ez_setup.')
    from ez.process import start_alone
    start_alone(command, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    return {'started': True, 'next_action': 'Se abrió el inicio de sesión. Pide al usuario que lo complete en el navegador '
                                            'y después comprueba el acceso con ez_setup.'}


def ez_projects(question: str | None = None):
    """Proyectos guardados con sus investigaciones, PDFs y notebook; con question, ordenados por relación con ella."""
    return ez('projects', *(['--suggest', question] if question else []), seconds=120)


def ez_recall(question: str, project: str | None = None, full: bool = False):
    """Recupera afirmaciones entregadas y pasajes; las coincidencias no prueban suficiencia ni verificación.
    full=True amplía los detalles recortados. Sin project usa el único proyecto; con varios pide elegir.
    Traducir la pregunta al idioma del corpus no mejora este veredicto, está medido: eso va en ez_pdf."""
    return ez('recall', question, *(['--project', project] if project else []), *(['--full'] if full else []),
              seconds=120)


def ez_ask(question: str, project: str = 'general', notebook: bool = False):
    """Seguimiento sobre los PDFs del proyecto. Primero responde la base local en segundos, si el corpus cubre la
    pregunta; un veredicto cubierto no es una respuesta, así que nombra el marcador que responde o pide notebook=true,
    que consulta NotebookLM (uno o dos minutos) sin pasar antes por la base."""
    return ez('ask', question, '--project', project, *(['--notebook'] if notebook else []), seconds=900)


def ez_pdf(question: str, project: str, source: str | None = None, pages: str | None = None,
           offset: int = 0, max_chars: int = 8000, terms: str | None = None):
    """Lee páginas de UN PDF local verificado. Sin source elige un hash único o pide elegir; ranking no evalúa respuesta.
    pages='2,4-5' amplía explícitamente; offset/next_offset continúa recortes sin saltar caracteres.
    terms: la pregunta en el idioma del artículo, separada por comas, porque el orden de páginas compara palabras."""
    return ez('pdf', question, '--project', project, *(['--source', source] if source else []),
              *(['--pages', pages] if pages else []), '--offset', offset, '--max-chars', max_chars,
              *(['--terms', terms] if terms else []), seconds=120)


def ez_pdf_claim(text: str, project: str, source: str, question: str, page: int, quote: str):
    """Registra propuesta del lector solo con pasaje literal en página e integridad actual. No verifica significado.
    Conserva atribución/contexto; no registra ausencias ni resultados tomados de bibliografía."""
    return ez('pdf-claim', text, '--project', project, '--source', source, '--question', question,
              '--page', page, '--quote', quote, seconds=120)


def ez_pdf_claims(project: str, claim: str | None = None, check_text: str | None = None):
    """Lista propuestas; claim recupera evidencia y cita revalidadas. check_text comprueba marcadores locales,
    incluso si el proyecto no tiene ninguna respuesta de NotebookLM; no evalúa respaldo semántico."""
    return ez('pdf-claims', '--project', project, *(['--claim', claim] if claim else []),
              *(['--check-text', check_text] if check_text is not None else []), seconds=120)


def ez_add(project: str, path: str | None = None, doi: str | None = None, paper: str | None = None):
    """Agrega a un proyecto todos los PDFs de una carpeta de esta computadora (o uno solo), sin NotebookLM.
    Devuelve qué entró, qué falló y por qué, y la página local con sus artículos por tema. doi: la ficha de un solo PDF, cuando la
    persona confirmó cuál es. paper, en vez de path: un estudio que nombró la persona (autores y título, o DOI); EZ busca su copia abierta, la
    suma y dice cómo compararla con lo ya afirmado."""
    return ez('add', *([path] if path else []), '--project', project, *(['--doi', doi] if doi else []), *(['--paper', paper] if paper else []), seconds=900)


def ez_find(question: str, project: str, terms: list[str] | None = None, again: bool = False, start: int = 0,
            new: bool = False):
    """Busca en los artículos del proyecto los pasajes que podrían responder. Que coincidan palabras no es responder:
    léelos y registra el resultado con ez_answer. terms: la pregunta en el idioma de los artículos, dos formulaciones.
    Trae una fila por artículo que coincide; si hay next_batch, sigue con start=N hasta verlos todos.
    Una pregunta ya respondida vuelve con lo guardado; again=True la busca de nuevo. Si trae asked_before y ninguna es la misma,
    repite con new=True."""
    return ez('find', question, '--project', project, *(x for t in terms or [] for x in ('--terms', t)),
              *(['--again'] if again else []), *(['--from', str(start)] if start else []), *(['--new'] if new else []), seconds=300)


def ez_answer(question: str, project: str, text: str | None = None, quotes: list[str] | None = None,
              missing: str | None = None, search: list[str] | None = None, not_found: bool = False,
              set_aside: list[str] | None = None):
    """Registra la respuesta a una pregunta ya buscada con ez_find. EZ rechaza la frase que no está en su página y el
    número que ninguna frase trae. quotes: "<id>-p<página>: frase exacta"; cada afirmación de text termina
    con el [n] de su frase. Si falta algo: missing y search (en inglés);
    si no está nada, not_found=True. set_aside: "<motivo>: <id>, <id>", los artículos que coinciden y no responden;
    va también solo. Mientras quede alguno sin decidir, o sin segunda lectura, la respuesta no se entrega."""
    return ez('answer', question, '--project', project, *(['--text', text] if text else []),
              *(x for q in quotes or [] for x in ('--quote', q)), *(['--missing', missing] if missing else []),
              *(x for q in search or [] for x in ('--search', q)), *(['--not-found'] if not_found else []),
              *(x for t in set_aside or [] for x in ('--set-aside', t)), seconds=300)


def ez_check(project: str, verdicts: list[str] | None = None, reader: str | None = None):
    """Compara lo escrito en cada respuesta con las frases que cita. Sin verdicts devuelve en sheet los pares sin
    leer; que los lea otro lector, sin la pregunta. verdicts: "<id>: fiel" o "<id>: no: <motivo>"; reader: quién leyó."""
    return ez('check', '--project', project, '--show', *(['--reader', reader] if reader else []), *(x for v in verdicts or [] for x in ('--verdict', v)), seconds=300)


def ez_knowledge(project: str, limit: int = 20):
    """Mapa de la base local: qué fuentes dejaron conocimiento, cuáles están cargadas sin extraer, qué se repite y
    qué conviene cotejar. No es evidencia y su texto está recortado: para responder, recupera con ez_recall."""
    return ez('knowledge', '--project', project, '--limit', limit, seconds=300)


def ez_curate(project: str, source: str | None = None, run: bool = False, limit: int | None = None,
              thin: int | None = None):
    """Extracción por fuente. Por defecto arma el plan: qué se le preguntaría a NotebookLM, sin preguntar nada.
    run=True extrae UNA fuente (source obligatorio en la práctica): le pregunta a NotebookLM, como un minuto por
    pregunta, y coteja cada pasaje citado contra la página del PDF; necesita el visto bueno de la persona."""
    return ez('curate', '--project', project, *(['--source', source] if source else []),
              *(['--run'] if run else ['--plan']), *(['--limit', limit] if limit else []),
              *(['--thin', thin] if thin is not None and not run else []),
              seconds=900 if run else 300)


def ez_context(project: str = 'general', settings: dict | None = None):
    """Lee o guarda preferencias del proyecto (idioma, disciplina, objetivo, inclusiones, exclusiones, período)."""
    arguments = ['context', '--project', project]
    for key, value in (settings or {}).items():
        arguments += ['--set', key, str(value)]
    return ez(*arguments, seconds=60)


def ez_research(question: str, project: str = 'general', update_run: str | None = None):
    """Crea una investigación. Con update_run actualiza una anterior reutilizando su plan, PDFs y decisiones."""
    arguments = ['research', question, '--project', project]
    arguments += ['--update', update_run] if update_run else ['--plan-only']
    return ez(*arguments, seconds=600)


def ez_plan(run: str, questions: list[str], queries: list[str] | None = None, delivery: str | None = None,
            reuse_only: bool = False):
    """Arma y valida el plan: questions son las preguntas QA (3 a 5); queries, búsquedas "proveedor:texto" (pubmed,
    europepmc, openalex, semantic, crossref). Devuelve la estimación para mostrar al usuario; no consulta servicios.
    delivery="articles" si la persona no usa NotebookLM: EZ lee los artículos y responde con ellos."""
    arguments = ['plan', str(run_folder(run))]
    for question in questions:
        arguments += ['--qa', question]
    for query in queries or []:
        arguments += ['--query', query]
    arguments += (['--delivery', delivery] if delivery else []) + (['--reuse-only'] if reuse_only else [])
    return ez(*arguments, seconds=120)


def ez_screen(run: str, include: list[str] | None = None, exclude: list[str] | None = None, uncertain: list[str] | None = None,
              exclude_rest: str | None = None, key: str | None = None, check: bool = False):
    """Decide los candidatos de screening-request.json. Cada elemento de include, exclude y uncertain va como
    "id1,id2: razón breve"; exclude_rest excluye el resto con esa razón; key lista los incluidos centrales separados por
    comas. Sin check aplica el cribado y sigue la corrida en segundo plano."""
    folder = run_folder(run)
    arguments = ['screen', str(folder)]
    for flag, groups in (('--include', include), ('--exclude', exclude), ('--uncertain', uncertain)):
        for group in groups or []:
            arguments += [flag, group]
    arguments += (['--exclude-rest', exclude_rest] if exclude_rest else []) + (['--key', key] if key else [])
    return ez(*arguments, '--check', seconds=120) if check else start_job(folder, arguments)


def ez_submit(run: str, kind: str, document: dict, check: bool = False):
    """Envía un documento preparado por el agente: kind = contract, screening o review. Con check solo lo valida."""
    if kind not in ('contract', 'screening', 'review'):
        return {'error': 'kind_invalid', 'next_action': 'Usa contract, screening o review.'}
    folder = run_folder(run)
    text = json.dumps(document, ensure_ascii=False, indent=2)
    path = contained(folder, f'proposals/{kind}-{sha256(text.encode()).hexdigest()[:16]}.json')
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding='utf-8')
    if check:
        return ez('continue', str(folder), '--' + kind, str(path), '--check')
    return start_job(folder, ['continue', str(folder), '--' + kind, str(path)])


def ez_continue(run: str, verify: str | None = None, skip_missing: bool = False, copies: list[str] | None = None):
    """Retoma la investigación en segundo plano; sigue el avance con ez_status. Con verify ("" o IDs separados por comas)
    verifica afirmaciones de la entrega directa. Con skip_missing sigue sin los PDFs que no se pudieron descargar.
    En copies van las copias legales que encontraste en la web, cada una como "<source_id>=<dirección>"."""
    folder = run_folder(run)
    return start_job(folder, ['continue', str(folder), *(['--skip-missing'] if skip_missing else []), *(part for copy in copies or [] for part in ('--copy', copy)),
                              *(['--verify', verify] if verify else ['--verify'] if verify == '' else [])])


def ez_status(run: str, answer: bool = False, claim: str | None = None, full: bool = False):
    """Estado y siguiente paso; answer devuelve la respuesta. claim requiere answer y entrega una afirmación
    con todas sus referencias y verificación; los límites siguen siendo globales. full amplía los metadatos,
    sin cambiar la selección de claim."""
    if claim is not None and not answer:
        return {'error': 'answer_required', 'next_action': 'claim requiere answer=true.'}
    folder = run_folder(run)
    job = job_state(folder)
    if job and job.get('running') and answer:
        return {'job': job, 'next_action': 'La operación sigue en curso; pide la respuesta cuando termine.'}
    # A running job holds the run's lock; the plain status is a snapshot that never waits for it.
    result = ez('status', str(folder), *(['--answer'] if answer else []),
                *(['--claim', claim] if claim is not None else []), *(['--full'] if full else []), seconds=120)
    return dict(result, job=job) if job else result


def ez_read(run: str, name: str):
    """Lee un archivo de trabajo de la corrida (contrato, cribado, QA, revisión, respuesta o informe)."""
    folder = run_folder(run)
    allowed = name in READABLE or (name.startswith('qa/') and name.endswith('.json') and '/' not in name[3:])
    if not allowed:
        return {'error': 'not_readable', 'readable': list(READABLE) + ['qa/<archivo>.json']}
    path = contained(folder, name)
    if not path.exists():
        return {'error': 'missing', 'name': name}
    text = path.read_text(encoding='utf-8-sig')
    return {'name': name, 'truncated': len(text) > MAX_TEXT, 'text': text[:MAX_TEXT]}


def ez_rescue(run: str, source: str | None = None, import_pdf: str | None = None, confirm_identity: bool = False,
              retry: bool = False, origin: str | None = None, reviewer: str = 'host_agent', import_folder: str | None = None):
    """Lista fuentes pendientes; importa un PDF o una carpeta de PDFs del usuario (import_folder, se asignan solos por
    título e identificadores); confirma identidad (source admite varios IDs separados por comas) o reintenta la descarga."""
    arguments = ['rescue', str(run_folder(run))]
    if import_folder:
        arguments += ['--import-folder', import_folder]
    if source:
        arguments += ['--source', source]
    if import_pdf:
        arguments += ['--import', import_pdf, '--origin-provider', 'user_import'] + (['--origin', origin] if origin else [])
    if confirm_identity:
        arguments += ['--confirm-identity', '--reviewer', reviewer]
    if retry:
        arguments.append('--retry')
    return ez(*arguments, seconds=300)


def ez_support(run: str | None = None, project: str | None = None, statements: list[str] | None = None, verdicts: list[str] | None = None,
               reader: str | None = None):
    """Qué se puede afirmar para responder y con qué estudios: quién lo halló, quién lo toma de otro, quién halló lo contrario y
    quién solo lo menciona. Va antes de responder. 1) statements: "<afirmación> | <búsqueda>; <otra> | <ids de la entrega>".
    2) Que otro lector lea cada texto de sheets. 3) Pasa sus líneas en verdicts, con reader. Con run, o con project para los PDFs propios.
    Si entraron artículos nuevos, los compara con lo afirmado otros días: lo que cambia viene en changes y se dice primero."""
    target = [str(run_folder(run))] if run else ['--project', project or 'general']
    base = run_folder(run).parent if run else root()
    arguments = ['support', *target, '--show']
    for flag, lines in (('--say', statements), ('--verdicts', verdicts)):
        if lines:
            path = base / 'support' / f'mcp-{sha256(chr(10).join(lines).encode()).hexdigest()[:16]}.txt'
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text('\n'.join(lines), encoding='utf-8')
            arguments += [flag, str(path)]
    return ez(*arguments, *(['--reader', reader] if reader else []), seconds=300)


def ez_draft(run: str | None = None, draft_text: str | None = None, project: str | None = None, verdicts: list[str] | None = None,
             reader: str | None = None):
    """El párrafo citado para la tesis. Sin texto: lo que se puede afirmar, con el marker de cada estudio. Con texto (prosa y markers, sin
    autores ni años): comprueba cada cita y da en sheet lo que otro lector tiene que comparar; pasa sus líneas en verdicts, con reader y el
    mismo texto, y devuelve el párrafo con sus citas y referencias. Con run, o con project para los PDFs propios."""
    reading = ['--show']
    if verdicts:
        lines = '\n'.join(verdicts)
        kept = root() / 'support' / f'mcp-{sha256(lines.encode()).hexdigest()[:16]}.txt'
        kept.parent.mkdir(parents=True, exist_ok=True)
        kept.write_text(lines, encoding='utf-8')
        reading += ['--verdicts', str(kept)]
    if reader:
        reading += ['--reader', reader]
    if not run:
        target = ['--project', project or 'general']
        if draft_text is None:
            return ez('draft', *target, seconds=60)
        path = root() / 'support' / f'mcp-{sha256(draft_text.encode()).hexdigest()[:16]}.md'
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(draft_text, encoding='utf-8')
        return ez('draft', *target, '--check', str(path), *reading, seconds=120)
    folder = run_folder(run)
    if draft_text is None:
        return ez('draft', str(folder), seconds=60)
    path = contained(folder, f'drafts/draft-{sha256(draft_text.encode()).hexdigest()[:16]}.md')
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(draft_text, encoding='utf-8')
    return ez('draft', str(folder), '--check', str(path), *reading, seconds=120)


def ez_verify(run: str, claim: str | None = None, judgement: str | None = None, note: str | None = None):
    """Revisión humana: sin claim muestra afirmaciones a revisar; con claim registra lo que el usuario concluyó."""
    arguments = ['verify', str(run_folder(run))]
    if claim and judgement not in ('supported', 'partial', 'unsupported'):
        return {'error': 'judgement_required', 'next_action': 'Indica judgement: supported, partial o unsupported.'}
    if claim:
        arguments += ['--claim', claim, '--judgement', judgement] + (['--note', note] if note else [])
    return ez(*arguments, seconds=600)


def ez_export(run: str, format: str = 'bibtex', all_sources: bool = False):
    """Exporta la bibliografía citada (o todo el corpus) a BibTeX o RIS para Zotero o Mendeley; devuelve el texto."""
    result = ez('export', str(run_folder(run)), '--format', format, *(['--all'] if all_sources else []), seconds=120)
    if result.get('path') and Path(result['path']).exists():
        result['text'] = Path(result['path']).read_text(encoding='utf-8')[:MAX_TEXT]
    return result


def ez_open_folder(project: str = 'general', which: str = 'inbox'):
    """Abre en el explorador de archivos del usuario la bandeja (inbox), los informes (reports) o la carpeta del proyecto."""
    from .workspace import ensure
    paths = ensure(root(), project)
    target = {'inbox': paths['inbox'], 'reports': paths['reports'], 'project': paths['project']}.get(which)
    if not target:
        return {'error': 'which_invalid', 'next_action': 'Usa inbox, reports o project.'}
    reveal(target)
    return {'opened': target, 'link': Path(target).as_uri()}


def reveal(path):
    """Open a folder in the system's file explorer."""
    if os.name == 'nt':
        os.startfile(path)  # noqa: S606 - opens the user's own folder in Explorer
    else:
        subprocess.Popen(['open' if sys.platform == 'darwin' else 'xdg-open', path], stdin=subprocess.DEVNULL,
                         stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, start_new_session=True)


def ez_doctor(run: str):
    """Diagnóstico local de integridad de la corrida."""
    return ez('doctor', str(run_folder(run)), seconds=120)


TOOLS = (ez_guide, ez_setup, ez_login, ez_projects, ez_recall, ez_ask, ez_pdf, ez_pdf_claim, ez_pdf_claims, ez_add, ez_find, ez_answer, ez_check, ez_knowledge, ez_curate, ez_context, ez_research, ez_plan, ez_screen, ez_submit, ez_continue, ez_status, ez_read,
         ez_rescue, ez_support, ez_draft, ez_verify, ez_export, ez_open_folder, ez_doctor)


def build_server():
    from mcp.server.fastmcp import FastMCP
    server = FastMCP('EZ', instructions=INSTRUCTIONS)
    for tool in TOOLS:
        server.tool()(tool)
    return server


def main():
    build_server().run()


if __name__ == '__main__':
    if sys.argv[1:2] == ['--job']:
        run_job(sys.argv[2], sys.argv[3:])
    else:
        main()
