"""Audit actual compiled output, not merely source naming or compile inventory."""
import json
from pathlib import Path
import re

ROOT = Path(__file__).resolve().parents[2]
CACHE = Path('/tmp/oc-product-ui-separation-20261105/cockpit')


def main():
    server = CACHE / 'panel/dist/panel/src/server.js'
    visited = set()

    def walk(path):
        path = path.resolve()
        if path in visited:
            return
        visited.add(path)
        assert path.is_file(), path
        for spec in re.findall(r'(?:from\s*|import\s*)["\']([^"\']+)["\']', path.read_text()):
            if spec.startswith('.'):
                dependency = (path.parent / spec).resolve()
                assert dependency.name not in {'assistant.js', 'team-ops.js'}, dependency
                walk(dependency)

    walk(server)
    # tsc emits unused compatibility modules too; only import closure is executable.
    product = CACHE / 'web-next/dist'
    manifest = json.loads((ROOT / 'deployment/product-source-manifest.json').read_text())
    signatures = manifest['bundle_signatures'] + ['Notebook Hermes', 'Resident Hermes',
        '/notebook-assistant/', 'streamAssistantEvents', '/team/ops/assistant/']
    bundles = list(product.rglob('*.js'))
    assert bundles
    for path in bundles:
        text = path.read_text()
        for signature in signatures:
            assert signature not in text, (path, signature)
    mock = CACHE / 'web-next/dist-mock-hermes'
    assert (mock / 'index.html').is_file()
    assert not (mock / 'mock-hermes/index.html').exists()
    print(f'COMPILED_BOUNDARIES_PASS: Panel {len(visited)} reachable modules; {len(bundles)} product JS bundles; mock root index')


if __name__ == '__main__':
    main()