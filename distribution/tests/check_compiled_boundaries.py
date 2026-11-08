"""Audit actual compiled output, not merely source naming or compile inventory."""
import json
import os
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
CACHE = Path(os.environ.get('OC_PRODUCT_UI_CACHE', '/tmp/oc-product-ui-separation-20261105')) / 'cockpit'


def main():
    # The Web client is the only compiled product frontend; it talks to the
    # OC App /v1 API directly, so there is no intermediate server bundle.
    product = CACHE / 'web-next/dist'
    manifest = json.loads((ROOT / 'deployment/product-source-manifest.json').read_text())
    signatures = manifest['bundle_signatures'] + ['Notebook Hermes', 'Resident Hermes',
        '/notebook-assistant/', 'streamAssistantEvents', '/team/ops/assistant/']
    bundles = list(product.rglob('*.js'))
    assert bundles
    # Dedicated legacy modules must not even be emitted into the product package.
    assert not [path for path in bundles if path.name in {'assistant.js', 'team-ops.js'}]
    for path in bundles:
        text = path.read_text()
        for signature in signatures:
            assert signature not in text, (path, signature)
    assert not (CACHE / 'web-next/dist-mock-hermes').exists()
    print(f'COMPILED_BOUNDARIES_PASS: {len(bundles)} product JS bundles; no private mock artifact')


if __name__ == '__main__':
    main()
