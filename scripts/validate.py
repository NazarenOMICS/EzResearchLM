"""Offline validation. Does not initialize user configuration or contact services."""
from pathlib import Path
import argparse
import compileall
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from hashlib import sha256
import json
import os
import re
import subprocess
import sys
import time

ROOT = Path(__file__).resolve().parents[1]


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--report', type=Path, help='Optional local JSON evidence file (never implies authenticated E2E).')
    args = parser.parse_args()
    report = {'at': datetime.now(timezone.utc).isoformat(), 'python': sys.version, 'kind': 'offline',
              'authenticated_e2e': False, 'suites': [], 'status': 'running'}
    env = os.environ.copy()
    env['PYTHONPATH'] = os.pathsep.join([str(ROOT / 'packages'), str(ROOT / 'packages/paper_search'), env.get('PYTHONPATH', '')])
    # The same offline settings as tests/__init__.py, which `discover -s tests` does not import: long commands in the
    # foreground (a detached worker would not see the tests' service doubles), no real NotebookLM session renewal.
    env.update(EZRESEARCH_FOREGROUND='1', EZRESEARCH_LOGIN_WAIT_SECONDS='0', EZRESEARCH_NO_SESSION_RENEWAL='1')
    code = 1
    try:
        for folder in ('packages', 'scripts'):
            if not compileall.compile_dir(str(ROOT / folder), quiet=1):
                report['status'] = 'compile_failed'
                return code
        for folder in ('packages/paper_search/tests', 'tests'):
            if (ROOT / folder).is_dir():
                started = time.monotonic()

                def run(module, folder=folder):
                    return subprocess.run([sys.executable, '-m', 'unittest', 'discover', '-s', str(ROOT / folder), '-p', module.name], env=env, timeout=900,
                                          creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0),
                                          stdout=subprocess.PIPE, stderr=subprocess.STDOUT, encoding='utf-8', errors='replace')
                # Each module in its own process, the longest first: one after the other they took twelve minutes, and with the computer busy they ran
                # out of time without a single failure (2026-12-29).
                modules = sorted((ROOT / folder).glob('test*.py'), key=lambda path: -path.stat().st_size)
                with ThreadPoolExecutor(min(4, os.cpu_count() or 1)) as pool:
                    results = list(pool.map(run, modules))
                output = ''.join(result.stdout for result in results)
                print(output, end='', flush=True)
                tests, failed = sum(map(int, re.findall(r'^Ran (\d+) tests?', output, re.M))), next((r.returncode for r in results if r.returncode), 0)
                elapsed = time.monotonic() - started
                print(f'{folder}: {tests} tests in {len(modules)} modules, {elapsed:.0f} s, {"FAILED" if failed else "OK"}', flush=True)
                report['suites'].append({'suite': folder, 'exit_code': failed, 'tests': tests,
                                         'elapsed_seconds': elapsed, 'output_sha256': sha256(output.encode()).hexdigest()})
                if failed:
                    report['status'] = 'failed'
                    return failed
        report['status'] = 'passed'
        code = 0
        return code
    finally:
        if args.report:
            paths = [p for folder in ('packages', 'scripts', 'tests') for p in (ROOT / folder).rglob('*')
                     if p.is_file() and p.suffix in ('.py', '.json') and '__pycache__' not in p.parts]
            paths.extend([ROOT / 'pyproject.toml', ROOT / 'requirements.lock', ROOT / '.github/workflows/ci.yml'])
            report['source_hashes'] = {str(p.relative_to(ROOT)).replace('\\', '/'): sha256(p.read_bytes()).hexdigest() for p in sorted(paths)}
            args.report.parent.mkdir(parents=True, exist_ok=True)
            args.report.write_text(json.dumps(report, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')


if __name__ == '__main__':
    raise SystemExit(main())
