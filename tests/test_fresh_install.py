"""A clean install of 2026-10-19: EZ's NotebookLM had Playwright but not the Chromium its version needs."""
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from ez.process import Result


class InstallBringsTheLoginBrowser(unittest.TestCase):
    def test_installing_notebooklm_also_downloads_chromium(self):
        from ez.setup import prepare
        calls = []

        def run(argv, timeout=60, **_):
            calls.append([str(a) for a in argv])
            return Result(0, '', '', None)

        with tempfile.TemporaryDirectory() as temp, patch('pathlib.Path.home', return_value=Path(temp)), \
                patch('ez.setup.run', side_effect=run), patch('ez.setup.executable', return_value=None):
            prepare(Path(temp) / 'runs', install_notebooklm=True)
        self.assertTrue(any(c[1:] == ['-m', 'playwright', 'install', 'chromium'] for c in calls), calls)

    def test_a_failed_browser_download_is_named_and_retryable(self):
        from ez.setup import prepare

        def run(argv, timeout=60, **_):
            failed = [str(a) for a in argv][1:3] == ['-m', 'playwright']
            return Result(1 if failed else 0, '', 'ECONNRESET' if failed else '', None)

        with tempfile.TemporaryDirectory() as temp, patch('pathlib.Path.home', return_value=Path(temp)), \
                patch('ez.setup.run', side_effect=run), patch('ez.setup.executable', return_value=None), \
                self.assertRaisesRegex(OSError, 'navegador'):
            prepare(Path(temp) / 'runs', install_notebooklm=True)


class TheWaitingSubagentOnlyWaits(unittest.TestCase):
    """Two thirds of a live run's 89,7 M cache tokens were mechanical turns, each carrying 689.000 tokens of
    context (2026-12-13); the waiting is the part worth delegating, and the reading is not."""
    def definition(self):
        return (Path(__file__).resolve().parents[1] / '.claude' / 'agents' / 'ez-corredor.md').read_text(encoding='utf-8')

    def test_it_runs_the_wait_and_reads_nothing(self):
        text = self.definition()
        self.assertIn('model: haiku', text)
        self.assertIn('ez wait', text)
        self.assertIn('tools: Bash', text)
        for forbidden in ('report.md', '--full', 'afirmación'):
            self.assertIn(forbidden, text)  # named as what it must never touch

    def test_the_operator_guide_carries_the_same_boundary(self):
        text = (Path(__file__).resolve().parents[1] / 'AGENTS.md').read_text(encoding='utf-8')
        self.assertIn('Delegate the waiting, never the reading', text)


class MissingChromiumIsDetected(unittest.TestCase):
    def test_playwright_without_its_browser_counts_as_missing(self):
        from ez.setup import login_browser_missing
        with tempfile.TemporaryDirectory() as temp:
            absent, present = Path(temp) / 'chrome-missing.exe', Path(temp) / 'chrome.exe'
            present.write_text('')
            for path, missing in ((absent, True), (present, False)):
                with self.subTest(path=path.name), patch('ez.setup.notebooklm_python', return_value='py'), \
                        patch('ez.setup.run', return_value=Result(0, str(path) + '\n', '', None)):
                    self.assertEqual(login_browser_missing('notebooklm'), missing)

    def test_the_login_window_names_a_missing_browser(self):
        from ez.notebook_login import outcome_of
        error = Exception("BrowserType.launch_persistent_context: Executable doesn't exist at C:\\ms-playwright\\chrome.exe")
        self.assertEqual(outcome_of(error), 'browser_missing')
        self.assertEqual(outcome_of(Exception('Target page, context or browser has been closed')), 'browser_closed')

    def test_a_browser_windows_refuses_to_start_is_told_apart_from_a_missing_one(self):
        from ez.notebook_login import detail_of, outcome_of
        refused = Exception('BrowserType.launch_persistent_context: Browser closed.\n'
                            'La aplicacion no se puede iniciar correctamente (0xc000007b).\n'
                            'side-by-side configuration is incorrect')
        self.assertEqual(outcome_of(refused), 'browser_wont_start')
        self.assertIn('0xc000007b', detail_of(refused))
        self.assertNotIn('\n', detail_of(refused))
        self.assertEqual(outcome_of(Exception('a' * 900 + ' side-by-side')), 'browser_wont_start')
        self.assertEqual(len(detail_of(Exception('a' * 900))), 401)  # bounded, and says it was cut

    def test_start_login_reports_what_windows_said_instead_of_a_type_name(self):
        import ez.setup
        from ez.state import atomic_json
        with tempfile.TemporaryDirectory() as temp:
            status = Path(temp) / 'login.json'

            def popen(*args, **kwargs):
                atomic_json(status, {'state': 'browser_wont_start', 'finished_at': 'now',
                                     'detail': 'La aplicacion no se puede iniciar correctamente (0xc000007b).'})

            with patch('ez.setup.executable', return_value='notebooklm'), patch('ez.setup.notebooklm_python', return_value='py'), \
                    patch('ez.setup.run', return_value=Result(1, '', 'not authenticated', None)), \
                    patch('ez.setup.LOGIN_STATUS', status), patch('subprocess.Popen', side_effect=popen):
                value = ez.setup.start_login(wait_seconds=2)
        self.assertEqual(value['login_status'], 'browser_wont_start')
        self.assertIn('0xc000007b', value['detail'])
        self.assertIn('0xc000007b', value['next_action'])
        self.assertIn('Visual C++', value['next_action'])
        self.assertIn('ez setup --install-notebooklm', value['next_action'])

    def test_a_profile_that_only_looks_signed_in_is_named_as_such(self):
        import ez.setup
        from ez.state import atomic_json
        with tempfile.TemporaryDirectory() as temp:
            status = Path(temp) / 'login.json'

            def popen(*args, **kwargs):
                atomic_json(status, {'state': 'saved_session_invalid', 'finished_at': 'now'})

            with patch('ez.setup.executable', return_value='notebooklm'), patch('ez.setup.notebooklm_python', return_value='py'), \
                    patch('ez.setup.run', return_value=Result(1, '', 'not authenticated', None)), \
                    patch('ez.setup.LOGIN_STATUS', status), patch('subprocess.Popen', side_effect=popen):
                value = ez.setup.start_login(wait_seconds=2)
        self.assertEqual(value['login_status'], 'saved_session_invalid')
        self.assertIn('sesión vieja o incompleta', value['next_action'])
        self.assertNotIn('detail', value)

    def test_start_login_says_how_to_install_the_browser(self):
        import ez.setup
        from ez.state import atomic_json
        with tempfile.TemporaryDirectory() as temp:
            status = Path(temp) / 'login.json'

            def popen(*args, **kwargs):
                atomic_json(status, {'state': 'browser_missing', 'finished_at': 'now'})

            with patch('ez.setup.executable', return_value='notebooklm'), patch('ez.setup.notebooklm_python', return_value='py'), \
                    patch('ez.setup.run', return_value=Result(1, '', 'not authenticated', None)), \
                    patch('ez.setup.LOGIN_STATUS', status), patch('subprocess.Popen', side_effect=popen):
                value = ez.setup.start_login(wait_seconds=2)
        self.assertEqual(value['login_status'], 'browser_missing')
        self.assertIn('ez setup --install-notebooklm', value['next_action'])
        self.assertNotIn('pide a la persona', value['next_action'])


class SetupCommandsDoNotDependOnTheFolder(unittest.TestCase):
    def test_setup_creates_the_environment_inside_the_clone(self):
        # The agent ran clone, venv and pip from the parent folder: the venv landed in Documents\.venv.
        text = (Path(__file__).resolve().parents[1] / 'SETUP.md').read_text(encoding='utf-8')
        self.assertIn('Set-Location', text)
        self.assertIn('300 s', text)


if __name__ == '__main__':
    unittest.main()


class EveryCommandIsSpelledAsItMustBeTypedTests(unittest.TestCase):
    """The install was fine and install.json pointed at the right path, but the environment's folder was not on
    Windows' PATH, so a new terminal answered that `ez` does not exist and the machine's own owner could not run
    it (2026-12-24)."""

    def test_the_bare_name_is_kept_when_it_resolves_to_this_install(self):
        from ez.setup import spelled
        self.assertEqual(spelled('ez setup --login', 'ez'), 'ez setup --login')

    def test_otherwise_the_full_path_replaces_the_name(self):
        from ez.setup import spelled
        self.assertEqual(spelled('ez setup --login', '& "C:\\Users\\A\\EZ\\.venv\\Scripts\\ez.exe"'),
                         '& "C:\\Users\\A\\EZ\\.venv\\Scripts\\ez.exe" setup --login')

    def test_a_command_that_is_not_ez_is_left_alone(self):
        from ez.setup import spelled
        self.assertEqual(spelled('open the inbox_link', '& "C:\\EZ\\ez.exe"'), 'open the inbox_link')

    def test_every_onboarding_step_carries_the_form_the_person_must_type(self):
        from ez.setup import onboarding
        steps = onboarding({}, prefix='& "C:\\EZ\\ez.exe"')
        self.assertTrue(steps)
        for step in steps:
            self.assertTrue(step['command'].startswith('& "C:\\EZ\\ez.exe" '), step['command'])

    def test_the_path_is_quoted_so_a_folder_with_spaces_still_runs(self):
        from ez.setup import spelled
        spelled_out = spelled('ez setup --check', '& "C:\\Mis documentos\\EZ\\ez.exe"')
        self.assertIn('"C:\\Mis documentos\\EZ\\ez.exe"', spelled_out)


class TheInstallIsOneCommandTests(unittest.TestCase):
    """Five lines with a trap the file itself documented: in a test (2026-10-19) the environment was created in
    the folder above because the terminal was not in the clone. Checked by reading the scripts, because neither
    PowerShell nor a clean Windows is available here."""

    def scripts(self):
        from ez.paths import runtime_root
        root = runtime_root()
        return ((root / 'scripts/install.ps1').read_text(encoding='utf-8'),
                (root / 'scripts/install.sh').read_text(encoding='utf-8'))

    def test_the_environment_is_created_inside_the_clone(self):
        windows, unix = self.scripts()
        self.assertLess(windows.index('Push-Location $Folder'), windows.index('python -m venv .venv'))
        self.assertLess(unix.index('cd "$folder"'), unix.index('python3 -m venv .venv'))

    def test_the_lock_is_honoured_so_the_install_is_the_measured_one(self):
        for script in self.scripts():
            self.assertIn('-c requirements.lock', script)

    def test_it_ends_by_saying_how_to_call_ez_on_this_machine(self):
        windows, unix = self.scripts()
        self.assertIn('NO está en el PATH', windows)
        self.assertIn('setup --check', windows)
        self.assertIn('no está en el PATH', unix)

    def test_the_path_is_only_touched_when_it_is_asked_for(self):
        windows, _ = self.scripts()
        self.assertIn('[switch]$AddToPath', windows)
        self.assertLess(windows.index('if ($AddToPath)'), windows.index("SetValue('Path'"))

    def test_the_path_is_read_raw_so_that_writing_it_back_does_not_bake_it(self):
        # [Environment]::GetEnvironmentVariable returns the PATH already expanded, so writing it back turns
        # «%USERPROFILE%\...» into a fixed path and breaks the PATH of anyone who uses variables there.
        windows, _ = self.scripts()
        self.assertIn('DoNotExpandEnvironmentNames', windows)
        self.assertNotIn("GetEnvironmentVariable('Path'", windows)
        # And failing to write the PATH never leaves the install half done.
        self.assertLess(windows.index("SetValue('Path'"), windows.index('No se pudo escribir el PATH'))

    def test_the_version_check_survives_windows_powershell(self):
        # Windows PowerShell 5.1 le saca las comillas dobles al código que le pasa a Python, así que el chequeo
        # de versión moría con SyntaxError antes de instalar nada y la persona veía «You cannot call a method on
        # a null-valued expression» (primera corrida real en Windows, 2026-12-25).
        windows, _ = self.scripts()
        check = [line for line in windows.splitlines() if 'sys.version_info' in line]
        self.assertTrue(check)
        for line in check:
            self.assertNotIn('"', line, line)

    def test_the_file_carries_a_bom_so_the_accents_survive(self):
        # Sin BOM, Windows PowerShell 5.1 lo lee con otra codificación y los acentos salen rotos («ayÃºdame»).
        from ez.paths import runtime_root
        self.assertTrue((runtime_root() / 'scripts/install.ps1').read_bytes().startswith(b'\xef\xbb\xbf'))

    def test_a_user_without_a_path_of_their_own_is_not_an_error(self):
        # GetValueKind tira cuando el valor no existe, y después el script igual mandaba a escribir «ez» a secas.
        windows, _ = self.scripts()
        self.assertIn("[string]$key.GetValue('Path'", windows)
        self.assertIn("elseif ($raw)", windows)
        self.assertLess(windows.index("SetValue('Path'"), windows.index('Mientras tanto, llámalo con su ruta'))

    def test_windows_is_told_that_the_path_changed(self):
        # Escribir el registro no avisa a nadie: sin esto una terminal nueva puede no ver «ez» hasta cerrar
        # sesión, y SetEnvironmentVariable, que sí avisa, expande los «%…%».
        windows, _ = self.scripts()
        self.assertIn('WM_SETTINGCHANGE', windows)
        self.assertLess(windows.index("SetValue('Path'"), windows.index('Announce-Path\n'))

    def test_it_refuses_a_folder_that_holds_something_else(self):
        windows, unix = self.scripts()
        self.assertIn('no está vacía', windows)
        self.assertIn('no está vacía', unix)
