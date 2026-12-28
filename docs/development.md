# Developing EZresearchLM

For agents and people changing EZ's code or documentation. To operate EZ for a person, read
`AGENTS.md` instead.

## Rules

1. Never invent data, references or results. If something cannot be verified (for example,
   the network blocks PubMed or OpenAlex), say so; do not simulate it.
2. Do not commit `.env`, PDFs, NotebookLM exports, run folders, cookies or tokens; do not read
   or copy cookies. Anna's Archive and Sci-Hub are not supported; never automate access
   challenges.
3. Every behaviour change carries its test; every flow change, its update in
   `docs/ez-host-operator.md` or `docs/agent/` and a dated entry in `docs/roadmap.md`.
4. The gold set (`gold_set_benchmark/`) is for scoring only (`puntuar.py`). Agent-facing text
   (`AGENTS.md`, `CLAUDE.md`, `docs/ez-host-operator.md`, `docs/agent/`, `ez setup`'s
   introduction) never names its topics or authors; a test checks it.
5. Do not rewrite git history without explicit permission.

## Validation

Before committing:

```powershell
python scripts/validate.py
python -m pip install -e ".[dev]"
python -m pyflakes packages/ez tests scripts
```

The GitHub validation (`.github/workflows/ci.yml`) runs only by hand, so that it sends no emails:
nobody is told when something fails only there. On its Windows machines the temporary folder is a
short path (`C:\Users\RUNNER~1\...`) that resolves to another one, so a test that compares paths
must resolve both. To reproduce it here, point `TEMP` and `TMP` at a folder junction
(`New-Item -ItemType Junction`).

If packaging changes, install the wheel outside the checkout and run
`python -I scripts/check_installed.py` with that environment's Python.

## File integrity

Before committing edits to long-lived Markdown or index files:

1. Re-read the complete edited file with the agent's file-read tool when one is available. Do
   not rely only on shell views such as `cat`, `tail` or `wc`: a sandboxed shell can show
   stale or truncated content.
2. Confirm the file ends at the expected final section or sentence.
3. Review `git diff --stat` and the full `git diff` before staging. Unexpected large deletions
   or mid-word endings are blockers.

## How long a call took

Every `external_result` carries `seconds`. Without it, the only way to tell the time spent waiting for
NotebookLM from the time spent in EZ was the gap between two events, which holds both.
`scripts/profile_notebook.py` reads a finished run's journal and splits its wall time into NotebookLM, the
other external calls and what is outside the calls; on an older journal it falls back to the gap and says so,
per run and per operation, instead of passing one measurement off as the other.

## Verifying a journal once per query

`Store.state()` keeps the state it verified in this process, keyed by the size and time of the journal and of
its snapshot: a `recall` verified each journal twice, once to list the runs and once to read the delivery, and
with 223 MB of journals that was about 0,4 s of a 4,0 s query. The hash is computed again whenever either file
changes, so a replaced, altered or cut journal is refused as before, and a snapshot still to be stamped with
its first event is read rather than trusted.

## The journal's documents

A transaction records each document it writes. `sources.json` is recorded as the entries that changed since
the previous transaction (`delta`: the key that names an entry, the hash of the value it builds on, the order
of the ids and the changed entries), because over 90 % of a journal's bytes were the same source entry copied
again. Every other document is recorded whole, as before, and so is `sources.json` when nothing changed or an
entry lacks its key.

What the chain hashes is the event's own body, so a delta is verified exactly as a whole document was: a
changed byte still breaks the hash, a cut journal is still caught by the snapshot's length, and a delta whose
base does not match what the journal rebuilt raises `ContractError`. `Store.projected()` rebuilds the last
value of every document from the journal alone, and `recover` repairs the files from that. A journal written
before this existed holds only `value`, is read unchanged and is never migrated.

## Measurements that change a PDF

A copy of the data folder is not an isolated copy of the PDFs. `link_or_copy` puts the same bytes in every
run that reuses a source, so one file can carry 20 names, and a run that EZ creates inside the copy links
back to the PDFs of the installation. Writing over such a file changes the installation's evidence: it
happened on 2026-12-24, when a measurement replaced one PDF in a copy and three names under
`~/.ezresearch/runs` changed with it for about two minutes.

So a measurement that has to make a PDF fail its hash **deletes the name and writes a new file in its
place**, never writes over it, and keeps its backup as a separate file, not as another link. `Path.stat()`
reports `st_nlink`: more than one means the bytes are shared.

## Repository layout

| Resource | Path |
|---|---|
| EZ package | `packages/ez/` |
| Literature search providers | `packages/paper_search/` |
| Agent guide (core and sections) | `docs/ez-host-operator.md`, `docs/agent/` |
| User guide | `docs/ez-user-guide.md` |
| Tests | `tests/`, `packages/paper_search/tests/` |
| Claude Desktop extension | `desktop/` |
| Benchmark and gold set | `gold_set_benchmark/` |
| Score of `recall` against the question bank | `gold_set_benchmark/puntuar_recall.py` |
| Simulated end-to-end test (student agent and operator agent) | `scripts/simulate_user.py` — records the operator's calls per turn, never their results |
| Weight of each JSON answer the agent receives | `scripts/profile_answers.py` |
| Plan in force | `docs/roadmap.md` |

Runs live outside the repository, in `~/.ezresearch/runs` by default (`EZRESEARCH_RUNS_ROOT`
overrides it). Projects, inboxes and reports are described in `docs/carpetas.md`. Runs created
by the PowerShell wrappers of earlier versions can be inspected with
`ez doctor <path> --migration-preview --json`; apply only the reviewed preview hash.

## Acquisition order

1. direct PDF URL
2. PMC OA PDF or archive
3. Europe PMC and OpenAlex source-native open access
4. Unpaywall
5. CORE, OpenAIRE and repository locations

When every route fails, the source stays `manual_needed`: the person drops the PDF in the
project inbox or imports it with `ez rescue <run> --source <id> --import <pdf>`, and its origin
is recorded.

## Preguntas en paralelo a NotebookLM

`Engine.notebook_many(arg_lists, seconds)` manda varias preguntas a la vez y lee cada resultado con
`notebook_result`, el mismo lector que usa una pregunta sola, así que las pausas (`question_too_long`,
`quota_exhausted`, `auth_required`, formato no reconocido) son las de siempre. Cuántas van juntas lo dice
`questions_at_once()`: `EZ_QUESTIONS_AT_ONCE`, 2 por omisión, con tope en `PARALLEL_WORKERS`. `qa()` arma las
tandas y escribe y asienta cada respuesta en orden, una transacción por respuesta, como cuando iban de a una.
`prefetch_verification(batches)` pide de a dos los lotes sin respuesta y los guarda con `keep_verification`, el
mismo recibo que escribe `verify`; después `verify` los encuentra guardados y no vuelve a preguntar. Si la
sesión vence en mitad de una tanda, el resto se pregunta de a una, porque la renovación del acceso vive en el
camino de una pregunta sola. Medición y motivo: la entrada «Preguntar de a dos» de `docs/roadmap.md`.

`Engine.send_uploads(notebook_id, to_upload, already, total)` manda los PDF preparados en tandas de
`uploads_at_once()` (`EZ_UPLOADS_AT_ONCE`, 2 por omisión). `upload()` hace primero la reconciliación de todas las
fuentes y recién entonces entrega la lista de lo que falta subir, así que el emparejamiento con lo remoto sigue
siendo una sola pasada. Cada tanda queda marcada como pendiente en el manifiesto antes de salir, y las pausas de
acceso, instalación o cuota limpian esa marca solo en las fuentes que todavía no tienen id.

`knowledge.asserts_absence(text, extra=())` decide si una afirmación dice que el trabajo no trae algo, que es lo
que ninguna página puede probar. Suma los verbos de reportar en negativo (`ABSENCE_VERBS`, con o sin «se») a las
frases fijas de `ABSENCE_PHRASES`, y deja afuera los de observar, porque esos expresan un resultado del trabajo.
`profile_notebook.py` une los intervalos de las llamadas (`started_at` + `seconds`) en vez de sumar duraciones,
porque dos llamadas simultáneas comparten segundos.

