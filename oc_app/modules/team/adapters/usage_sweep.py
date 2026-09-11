"""Pull collection only; request/CLI queries use SQL read_state, never sweep."""
import json
from . import gateway_usage, hermes_usage


class UsageSweep:
    def __init__(self, store, *, gateway_url=None, gateway_source=None,
                 hermes_source=None, hermes_loader=None, adapters=None):
        self.store = store
        self.adapters = adapters if adapters is not None else (
            ('gateway', lambda: gateway_usage.scrape(store=store, url=gateway_url, source=gateway_source)),
            ('hermes', lambda: hermes_usage.scrape(store=store, source=hermes_source,
                                                entries_loader=hermes_loader)))

    def sweep(self):
        results = {}
        for name, collect in self.adapters:
            try:
                results[name] = collect()
            except Exception:
                self.store.warning(replayable=True)
                results[name] = {'__error__': 'collection failed; cursor retained'}
        return results

    def read_state(self):
        return self.store.read_state()

    def main(self, argv=None):
        import sys
        argv = list(sys.argv[1:] if argv is None else argv)
        if argv == ['--selftest']:
            return _selftest()
        if argv:
            raise ValueError('usage sweep accepts no arguments')
        results = self.sweep()
        self.store.write_state(results)
        print(json.dumps(results, ensure_ascii=False))
        return int(any('__error__' in value for value in results.values()))


def _selftest():
    from oc_app.tests.team_sql_fixture import fixture
    from .sql_usage import UsageStore
    with fixture() as runtime:
        store = UsageStore(factory=runtime.relational)
        def fail():
            raise OSError('injected')
        sweep = UsageSweep(store, adapters=(('gateway',fail),('hermes',lambda: {'x':1})))
        assert store.read_state() == (None,0.0)
        result = sweep.sweep()
        assert set(result) == {'gateway','hermes'} and '__error__' in result['gateway']
        assert result['hermes'] == {'x':1}
        assert all(isinstance(v,dict) for v in result.values())
        assert store.write_state(result) == 'sql:usage:sweep'
        saved, at = sweep.read_state()
        assert saved == result and at > 0
    print('usage sweep SQL selftest PASS')
    return 0


def main(argv=None):
    import sys
    args = list(sys.argv[1:] if argv is None else argv)
    if args == ['--selftest']:
        return _selftest()
    from oc_app.bootstrap.operations import build_team_operations
    return build_team_operations().run_usage_sweep(args)


if __name__ == '__main__':
    raise SystemExit(main())
