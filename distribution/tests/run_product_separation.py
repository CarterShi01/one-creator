"""Offline cockpit/distribution regression; logs and frontend builds stay in /tmp."""
from pathlib import Path
import json
import os
import shutil
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[2]
CACHE = Path('/tmp/oc-product-ui-separation-20261105')
LOGS = CACHE / 'validation'


def main():
    LOGS.mkdir(parents=True, exist_ok=True)
    env = dict(os.environ, PYTHONPATH=str(ROOT.parent / 'contexture-mcp') + ':' + str(ROOT),
               PYTHONDONTWRITEBYTECODE='1')
    env['PATH'] = str(Path(sys.executable).parent) + ':/home/kexingshi/.nvm/versions/node/v22.23.4/bin:' + env['PATH']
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
        print(label, code, flush=True)
        if code:
            print(log.read_text(errors='replace')[-3500:], flush=True)

    selected = set(sys.argv[1:])
    for path in sorted((ROOT / 'distribution/tests').glob('*.py')):
        if path.name.startswith(('selftest_', 'check_')) and path.name != 'selftest_native_install.py':
            if not selected or path.stem in selected:
                run(path.stem, [sys.executable, str(path)])
    run('test_product_separation', [sys.executable, '-m', 'unittest', 'distribution.tests.test_product_separation'])
    # Native discovery launches Docker; explicitly outside this offline gate.
    results.append({'name': 'selftest_native_install', 'status': 'SKIP: live native CLI/Docker forbidden'})
    for name in ['contract', 'shared', 'frontend-core', 'panel', 'web-next']:
        shutil.copytree(ROOT / 'cockpit' / name, CACHE / 'cockpit' / name, dirs_exist_ok=True,
                        ignore=shutil.ignore_patterns('node_modules', 'dist', 'dist-mock-hermes', 'test-results', 'playwright-report', '*.tsbuildinfo'))
    for name in ['docs/handbook', 'website', 'cockpit/operations', 'tools']:
        shutil.copytree(ROOT / name, CACHE / name, dirs_exist_ok=True,
                        ignore=shutil.ignore_patterns('node_modules', 'dist', '__pycache__'))
    vectors = 'vendor/contexture/spec/node-catalog/canonicalization-vectors.json'
    (CACHE / vectors).parent.mkdir(parents=True, exist_ok=True)
    vector_source = ROOT / vectors
    if not vector_source.is_file():
        vector_source = ROOT.parent / 'contexture-mcp/spec/node-catalog/canonicalization-vectors.json'
    shutil.copy2(vector_source, CACHE / vectors)
    panel = CACHE / 'cockpit/panel'
    web = CACHE / 'cockpit/web-next'
    run('panel_all', ['npm', 'test'], panel)
    run('frontend_lint', ['npm', 'run', 'lint'], web)
    run('frontend_scripts', ['bash', '-c', 'node --test scripts/*.test.mjs'], web)
    run('frontend_migration', ['npm', 'run', 'check:migration'], web)
    run('frontend_build', ['npm', 'run', 'build'], web)
    run('mock_build', ['npm', 'run', 'build:mock-hermes'], web)
    run('mock_typecheck', ['node', 'node_modules/typescript/bin/tsc', '--ignoreConfig', '--noEmit', '--strict',
        '--skipLibCheck', '--jsx', 'react-jsx', '--target', 'ES2023', '--module', 'ESNext',
        '--moduleResolution', 'bundler', '--lib', 'ES2023,DOM', 'mock-hermes/main.tsx',
        'mock-hermes/transport.ts'], web)
    run('real_mock_facade_transport', [sys.executable, str(ROOT / 'cockpit/web-next/scripts/check-mock-facade.py'), '--http'])
    run('compiled_boundaries', [sys.executable, str(ROOT / 'distribution/tests/check_compiled_boundaries.py')])
    (LOGS / 'results.json').write_text(json.dumps(results, indent=2))
    return int(any(row.get('exit', 0) for row in results))


if __name__ == '__main__':
    raise SystemExit(main())