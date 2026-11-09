"""Offline frontend/distribution regression; logs and frontend builds stay in /tmp."""
from pathlib import Path
import json
import os
import shutil
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[2]
CACHE = Path(os.environ.get('OC_PRODUCT_UI_CACHE', '/tmp/oc-product-ui-separation-20261105'))
LOGS = CACHE / 'validation'


def main():
    LOGS.mkdir(parents=True, exist_ok=True)
    env = dict(os.environ, PYTHONPATH=str(ROOT.parent / 'contexture-mcp') + ':' + str(ROOT),
               PYTHONDONTWRITEBYTECODE='1')
    env['PATH'] = str(Path(sys.executable).parent) + ':/tmp/oc-ui-node-22/bin:/home/kexingshi/.nvm/versions/node/v22.23.4/bin:' + env['PATH']
    results = []

    def run(label, command, cwd=ROOT, timeout=240):
        log = LOGS / (label + '.log')
        try:
            with log.open('w') as stream:
                result = subprocess.run(command, cwd=cwd, env=env, stdout=stream, stderr=subprocess.STDOUT, timeout=timeout)
            code = result.returncode
        except subprocess.TimeoutExpired:
            code = 124
        results.append({'name': label, 'exit': code, 'log': str(log)})
        (LOGS / 'results.json').write_text(json.dumps(results, indent=2))
        print(label, code, flush=True)
        if code:
            print(log.read_text(errors='replace')[-3500:], flush=True)

    selected = set(sys.argv[1:])
    for path in sorted((ROOT / 'distribution/tests').glob('*.py')):
        if path.name.startswith(('selftest_', 'check_')) and path.name not in {'selftest_native_install.py', 'check_compiled_boundaries.py'}:
            if not selected or path.stem in selected:
                run(path.stem, [sys.executable, str(path)])
    run('test_product_separation', [sys.executable, '-m', 'unittest', 'distribution.tests.test_product_separation'])
    # Native discovery launches Docker; explicitly outside this offline gate.
    results.append({'name': 'selftest_native_install', 'status': 'SKIP: live native CLI/Docker forbidden'})
    for name in ['contract', 'frontend-core', 'workspace', 'web']:
        destination = CACHE / 'frontend' / name
        # Drop stale generated/removed sources from this disposable build cache,
        # preserving only dependency installs. Never touch any runtime Home.
        if destination.exists():
            for child in destination.iterdir():
                if child.name != 'node_modules':
                    if child.is_dir(): shutil.rmtree(child)
                    else: child.unlink()
        shutil.copytree(ROOT / 'frontend' / name, destination, dirs_exist_ok=True,
                        ignore=shutil.ignore_patterns('node_modules', 'dist', 'dist-mock-hermes', 'test-results', 'playwright-report', '*.tsbuildinfo'))
        if name == 'web':
            old_mock = destination / 'mock-hermes'
            if old_mock.exists(): shutil.rmtree(old_mock)
    for name in ['docs/handbook', 'official/site', 'official/identity/contract', 'tools']:
        shutil.copytree(ROOT / name, CACHE / name, dirs_exist_ok=True,
                        ignore=shutil.ignore_patterns('node_modules', 'dist', '__pycache__'))
    vectors = 'vendor/contexture/spec/node-catalog/canonicalization-vectors.json'
    (CACHE / vectors).parent.mkdir(parents=True, exist_ok=True)
    vector_source = ROOT / vectors
    if not vector_source.is_file():
        vector_source = ROOT.parent / 'contexture-mcp/spec/node-catalog/canonicalization-vectors.json'
    shutil.copy2(vector_source, CACHE / vectors)
    workspace = CACHE / 'frontend/workspace'
    web = CACHE / 'frontend/web'
    run('workspace_all', ['npm', 'test'], workspace)
    run('frontend_lint', ['npm', 'run', 'lint'], web)
    run('frontend_scripts', ['bash', '-c', 'node --test scripts/*.test.mjs'], web)
    run('frontend_migration', ['npm', 'run', 'check:migration'], web)
    run('frontend_build', ['npm', 'run', 'build'], web)
    run('compiled_boundaries', [sys.executable, str(ROOT / 'distribution/tests/check_compiled_boundaries.py')])
    (LOGS / 'results.json').write_text(json.dumps(results, indent=2))
    return int(any(row.get('exit', 0) for row in results))


if __name__ == '__main__':
    raise SystemExit(main())