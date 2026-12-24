"""The CI result cache must rerun on any input change and never turn a failure into a pass."""
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile

TOOLS = Path(__file__).resolve().parents[1] / 'tools'
with tempfile.TemporaryDirectory(prefix='passport-cache-') as directory:
    root = Path(directory) / 'repo'
    runs = Path(directory) / 'runs'
    (root / 'tools').mkdir(parents=True)
    shutil.copy(TOOLS / 'run_cached.py', root / 'tools')
    subprocess.run(['git', 'init', '-q', str(root)], check=True)
    (root / '.gitignore').write_text('.cache/\nmanaged_components/\nout.bin\n')
    source = root / 'source'
    component = root / 'managed_components/lib.c'
    component.parent.mkdir()
    component.write_text('1')

    def run(script, *flags):
        """Return (exit code, whether the command really ran)."""
        before = runs.read_text() if runs.exists() else ''
        result = subprocess.run([sys.executable, 'tools/run_cached.py', *flags, 'probe', 'sh', '-c',
                                 f'echo x >> "{runs}"; {script}'], cwd=root, capture_output=True, timeout=60)
        return result.returncode, runs.read_text() != before

    check = '! grep -q bad source'
    source.write_text('good')
    assert run(check) == (0, True)
    assert run(check) == (0, False)
    assert run(check, '--force') == (0, True)
    source.write_text('bad')
    assert run(check) == (1, True), 'a broken source must not replay the old pass'
    assert run(check) == (1, False), 'a replayed failure must stay a failure'
    source.write_text('good')
    assert run(check) == (0, True)
    component.write_text('22')
    assert run(check) == (0, True), 'git-ignored components are inputs too'
    (root / 'new_file').write_text('')
    assert run(check) == (0, True)

    build = 'echo built > out.bin'
    assert run(build, '--output', 'out.bin') == (0, True)
    assert run(build, '--output', 'out.bin') == (0, False)
    (root / 'out.bin').write_text('tampered')
    assert run(build, '--output', 'out.bin') == (0, True)
    assert (root / 'out.bin').read_text() == 'built\n'

    edit = 'echo edited >> source'
    assert run(edit) == (0, True)
    assert run(edit) == (0, True), 'a result from a tree edited mid-run must not be stored'

    units = [sys.executable, str(TOOLS / 'run_host_units.py')]
    for text, code in (('true\n\ntrue\n', 0), ('true\n\nfalse\ntrue\n', 1), ('', 1)):
        assert subprocess.run(units, input=text.encode(), capture_output=True).returncode == code
print('CI cache: invalidation, failure replay, output check and mid-run edits: PASS')
