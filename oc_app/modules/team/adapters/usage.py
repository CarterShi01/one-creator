"""Explicit SQL usage API. No global root, JSONL reader/writer or lazy init."""
from .sql_usage import UsageStore
from ..domain.usage import FAIL_OUTCOMES, FUNNEL_KINDS, METERED, NOT_METERED, ROLE_KIND


def record(name, *, store: UsageStore, **kwargs):
    return store.record(name, **kwargs)


def read_events(*, store: UsageStore, **kwargs):
    return store.read_events(**kwargs)


def usage_counts(*, store: UsageStore, **kwargs):
    return store.usage_counts(**kwargs)


def of(kind, name=None, *, store: UsageStore):
    return store.of(kind, name)


def _selftest():
    from oc_app.tests.team_sql_fixture import fixture
    with fixture() as runtime:
        store = UsageStore(factory=runtime.relational)
        assert store.usage_counts() == {}
        for name, kind, outcome, count, ts in (
            ('git-ops','skill',None,1,1), ('git-ops','skill','ok',1,2),
            ('lark-mcp','mcp',None,1,3), ('flaky-mcp','mcp','error',1,4),
            ('flaky-mcp','mcp','crashed',1,5), ('bulk-mcp','mcp',None,5,6),
            ('one-creator','learn_deposit',None,1,100), ('weekly-reflect','reflect_run','ok',1,200),
            ('weekly-reflect','reflect_run','error',1,300), ('my-skill','skill_candidate',None,1,400),
            ('my-skill','skill_promoted','candidate',1,500)):
            assert store.record(name,kind=kind,outcome=outcome,count=count,ts=ts)
        assert not store.record('bulk-mcp',count=0)
        assert not store.record('')
        assert store.usage_counts() == {'git-ops':2,'lark-mcp':1,'bulk-mcp':5}
        assert store.usage_counts(kinds={'skill_promoted'}) == {'my-skill':1}
        assert len(store.read_events(kinds=FUNNEL_KINDS)) == 5
        assert len(store.read_events(kinds=FUNNEL_KINDS,since_ts=300)) == 3
        assert all(set(e) <= {'ts','name','kind','hand','user','outcome','count'} for e in store.read_events())
        assert store.of('skill','git-ops') == 2
        assert store.of('mcp') == {'lark-mcp':1,'bulk-mcp':5}
        assert store.of('skill','nope') == 0
        assert store.of('role') is None and store.of('role','dev') is None
        assert all(e.get('kind') != 'role' for e in store.read_events())
        assert set(METERED) == {'role','skill','mcp'}
        assert set(NOT_METERED) == {'cc-plugin','command','hook'}
        from unittest.mock import patch
        with patch.object(store, 'append', side_effect=OSError('injected')):
            assert not store.record('x')
    print('usage SQL selftest PASS')
    return 0


def main(argv=None):
    import sys
    args = list(sys.argv[1:] if argv is None else argv)
    if args == ['--selftest']:
        return _selftest()
    from oc_app.bootstrap.operations import build_team_operations
    return build_team_operations().run_usage(args)


if __name__ == '__main__':
    raise SystemExit(main())
